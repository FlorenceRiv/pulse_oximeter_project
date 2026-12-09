"""
lit les mesures envoyees par l'arduino (oxymetre.ino) par port serie,
calcule le bpm (par fft) et la SpO2, et plot fft et signaux
"""
 
import serial
import numpy as np
import pandas as pd
from collections import deque
import matplotlib.pyplot as plt
import matplotlib
matplotlib.use("TkAgg") # update graph
 
# port serie ///////////////////////////////////////////////////////////
 
PORT = "hwgrep://Arduino&skip_busy" # chercher arduino
BAUD = 115_200 # Serial.begin() dans arduino
 
# parametres //////////////////////////////////////////////////////////
 
NMES = 200 # nbr de points dans la fenetre d'analyse
# Peri. acq.: 50ms par point -> 200 * 50ms = 10s (PERIODE dans arduino)
PAS_CALCUL = 20 # recalcule a chaque PAS_CALCUL nouveaux points (20 * 50ms = 1s)
 
# bande de frequence cardiaque
BPM_MIN = 40
BPM_MAX = 220
# (300 bpm max -> 60000ms/300bpm = 200ms entre battements minimum) (wikipedia)
# limite a 220 pour eviter grand pic qui n'etait pas le vrai bpm. 
# nous avons decide que detecter un bpm plus haut que 220 n'est pas necessaire pour notre mandat (personnes agees)
F_MIN = BPM_MIN / 60 # Hz
F_MAX = BPM_MAX / 60
 
# zerro-padding pour fft
FACTEUR_ZP = 8
"""
# zero padding est une option dans la librairie fft de python. recommandé pour améliorer résultats
# https://numpy.org/doc/stable/reference/generated/numpy.fft.ifftn.html
# https://www.mathworks.com/help/signal/ug/amplitude-estimation-and-zero-padding.html
"""
 
# droite spo2 calibree
A = 25.256
B = 98.131
 
# SPO2 /////////////////////////////////////////////////////////////////
 
def calc_R(dc_660, dc_940, ac_660, ac_940):
    return (ac_660 / dc_660) / (ac_940 / dc_940) # ratio
 
def calc_SPO2(R):
    return B - A * R # droite spo2(R)
 
# tous les calculs /////////////////////////////////////////////////////
 
def faire_calculs(df):
# df : les NMES dernieres mesures (t, visDC, visAC, irDC, irAC)
 
    # temps d'acquisition
    t = df["t"].to_numpy() / 1000 # ms -> s
    n = len(t)
    # periode d'acquisition reelle
    te = np.mean(np.diff(t)) # moyenne des différences entre temps d'acquisition = temps entre points
    duree = n * te # duree de la fenetre
 
    # dc. moyenne
    # techniquement DC change lentement mais moyenne evite outliers causés par mouvement
    dc_vis = df["visDC"].mean()
    dc_ir = df["irDC"].mean()
 
    # ac: enlever la moyenne sinon gros pic a 0 Hz qui ecrase le pic du pouls
    ac_vis = df["visAC"].to_numpy() - df["visAC"].mean()
    ac_ir = df["irAC"].to_numpy() - df["irAC"].mean()
 
    # fenetre de hann pour reduire les fuites spectrales (bords du signal)
    fenetre = np.hanning(n) # mettre np.ones(n) pour pas de fenetre
    ''' 
    numpy.hanning: (array en forme de cloche avec 1 au centre)
        Definition: 
            The Hanning window is a taper formed by using a weighted cosine.
        Parameters:
            M:int
                Number of points in the output window. If zero or less, an empty array is returned.
        Returns:
            out:ndarray, shape(M,)
                The window, with the maximum value normalized to one (the value one appears only if M is odd).
https://numpy.org/doc/stable/reference/generated/numpy.hanning.html#numpy-hanning
    '''
    # fft
    n_fft = FACTEUR_ZP * n # pour array FACTEUR_ZP fois plus grand que n (zero-padding)
    # multiplier signal par hann
    # abs prend module (valeurs complexes). rfft garde juste freq positives
    fft_vis = np.abs(np.fft.rfft(ac_vis * fenetre, n=n_fft)) # étape fft
    '''
    numpy.fft.rfft: fft on this long of an array
        Definition:
            Compute the one-dimensional discrete Fourier Transform for real input
        Parameters:
            a:array_like
                Input array
            n:int, optional
                Number of points along transformation axis in the input to use. 
                If n is larger, the input is padded with zeros
            ...
        Returns:
            out:complex ndarray
                The zero-padded input. 
                If n is even, the length of the transformed axis is (n/2)+1. 
                If n is odd, the length is (n+1)/2.
https://numpy.org/doc/stable/reference/generated/numpy.fft.rfft.html
    '''
    fft_ir = np.abs(np.fft.rfft(ac_ir * fenetre, n=n_fft))
    freq = np.fft.rfftfreq(n_fft, d=te) # axe des freq. en Hz
    '''
    numpy.fft.rfftfreq:
        Definition:
            Return the Discrete Fourier Transform sample frequencies (for usage with rfft, irfft).
            The returned float array f contains the frequency bin centers 
            in cycles per unit of the sample spacing (with zero at the start). 
        Parameters:
            n:int
                Window length.
            d:scalar, optional
                Sample spacing (inverse of the sampling rate). Defaults to 1.
        Returns:
            f:ndarray
                Array of length n//2 + 1 containing the sample frequencies.
https://numpy.org/doc/1.22/reference/generated/numpy.fft.rfftfreq.html#
    '''
 
    # amplitude signal ac
        # *2 pcq rfft donne juste valeurs positives
        # /np.sum(fenetre) pour redonner vraie amplitude que fenetre avait changé
            # equation 19, 23, 26 de (Heinzel et al., 2002) https://holometer.fnal.gov/GH_FFT.pdf
    ampl_vis = 2 * fft_vis / np.sum(fenetre)
    ampl_ir = 2 * fft_ir / np.sum(fenetre)
 
    # bpm: pic max dans ir ac
    bande = (freq >= F_MIN) & (freq <= F_MAX) # masque de bool
    i_pic_bande = np.argmax(fft_ir[bande]) # pic max dans bande
    i_pic = np.flatnonzero(bande)[i_pic_bande] # index dans le tableau complet. flatnonzero(bande) donne indices où bande==true
    f_pic = freq[i_pic] # match index pic fft à l'index sur le array de fréquences :)
    bpm = 60 * f_pic
 
    # spo2: amplitudes ac prises a la freq du pouls (meme index pour vis et ir)
    R = calc_R(dc_vis, dc_ir, ampl_vis[i_pic], ampl_ir[i_pic])
    spo2 = calc_SPO2(R)
 
    return {"bpm": bpm, "R": R, "spo2": spo2,
            "f_pic": f_pic, "freq": freq, "ampl_vis": ampl_vis, "ampl_ir": ampl_ir,
            "ac_vis": ac_vis, "ac_ir": ac_ir, "dc_vis": dc_vis, "dc_ir": dc_ir}
 
# graphique ////////////////////////////////////////////////////////////
 
plt.ion() # mode interactif
fig, (ax_1, ax_2) = plt.subplots(1, 2, figsize=(11, 4)) # cree figure. ax_1 fft, ax_2 signaux ac
 
def faire_graph(df, res):
    t = df["t"].to_numpy() / 1000 # ms -> s
    ax_1.clear() # efface l'ancien graph
    ax_2.clear()
 
    # fft
    ax_1.plot(res["freq"], res["ampl_vis"], color='r', linewidth=2, label="rouge (660nm)") # amplitude selon freq
    ax_1.plot(res["freq"], res["ampl_ir"], color='tab:red', linewidth=2, label="infra-rouge (940nm)")
    ax_1.axvline(res["f_pic"], linestyle="--", color="gray", linewidth=2) # pic du pouls
    ax_1.set_xlim(0, F_MAX + 1) # limite axe freq
    ax_1.set_xlabel("frequence (Hz)")
    ax_1.set_ylabel("intensité du signal capté")
    ax_1.legend(loc="upper right")
    # signaux ac
        # t - t[0] pour que l'axe parte de 0 s
            # signal ac+dc: voltage transmi à l'arduino par la photodiode qui capte l'intensité lumineuse
    ax_2.plot(t - t[0], df["visAC"].to_numpy() + df["visDC"].to_numpy(), color='r', label="rouge (660nm)")
    ax_2.plot(t - t[0], df["irAC"].to_numpy() + df["irDC"].to_numpy(), color='tab:red', label="infra-rouge (940nm)")
    ax_2.set_xlabel("temps (s)")
    ax_2.set_ylabel("signal ac+dc")
    #ax_2.legend(loc="upper right")
 
    # bpm et spo2 en gros
    #fig.suptitle(f"{res['bpm']:.0f} bpm        SpO2 : {res['spo2']:.1f} %",
    #             fontsize=32, fontweight="bold")
     
     # afficher "--" pour spo2 pour demo (si qqn bouge etc)
 
    if 75 <= res["spo2"] <= 100:
        txt_spo2 = f"{res['spo2']:.1f} %"
    else:
        txt_spo2 = "--"
    
    fig.suptitle(f"{res['bpm']:.0f} bpm        SpO2 : {txt_spo2}",
                 fontsize=32, fontweight="bold")

 
    fig.tight_layout()
    plt.pause(0.001) # refresh: laisse la fenetre se redessiner
 
# lecture serie ////////////////////////////////////////////////////////
 
ard = serial.serial_for_url(PORT, do_not_open=True)
ard.baudrate = BAUD
 
toutes = [] # toutes les mesures, sauvegardees dans mesures.csv a la fin
recentes = deque(maxlen=NMES) # fenetre glissante des NMES dernieres mesures
nouveaux = 0 # nbr de mesures depuis le dernier calcul
 
try:
    ard.open()
    ard.readline()
    while True:
        try:
            ligne = str(ard.readline().strip(), encoding="utf-8")
            valeurs = ligne.split('\t')
            paires = (val.split(":") for val in valeurs)
            rangée = {nom: float(val) for nom, val in paires}
        except ValueError:
            continue # ligne corrompue skip
        if len(rangée) != 5:
            continue # ligne incomplete (t, visDC, visAC, irDC, irAC)
 
        toutes.append(rangée)
        recentes.append(rangée)
        nouveaux += 1
 
        if len(recentes) == NMES and nouveaux >= PAS_CALCUL:
            nouveaux = 0
            df = pd.DataFrame(list(recentes))
            res = faire_calculs(df)
            print(f"bpm: {res['bpm']:.0f}   "
                      f"SpO2: {res['spo2']:.1f} %   (R = {res['R']:.3f})")
            faire_graph(df, res)
finally:
    ard.close()
    pd.DataFrame(toutes).to_csv("mesures.csv", index=False)
    plt.ioff()
    fig.savefig("graph.png")
