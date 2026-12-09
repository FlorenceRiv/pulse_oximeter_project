// reads and computes on the arduino (spo2, pulse)
// Less accurate. no fft because too heavy for the arduino



#define NMES 200
// ports voltages photodiodes
//#define B_VIS_AVG A0
#define B_VIS_DC A0
#define B_VIS_AC A1
//#define B_IR_AVG A2
#define B_IR_DC A2
#define B_IR_AC A3
// periode d'acquisition
#define PERIODE 50 // ms
#define DIST_MIN (200 / PERIODE) // entre points
// (300 bpm max -> 60000ms/300bpm = 200ms entre battements minimum) (wikipedia)


// unsigned integer, 16 bits
// -> range [0,1023] pour representer [0,5] Volts
// -> faire regle de 3 ?
uint32_t somme_vis_dc = 0; // pour faire moyenne dc /////////////////// * finalement pas tableau pour sauver espace
uint32_t somme_ir_dc  = 0;
uint16_t tableau_vis_ac[NMES]; // pour trouver pics ac (amplitude et bpm)
uint16_t tableau_ir_ac[NMES];


// 200bpm max = 3Hz max
// Peri. acq.: 50ms
// Freq. acq.: 20Hz
// 200 * 50ms = 10s
unsigned long chrono = 0; // millis() returns unsigned long
uint16_t idx = 0;


// infos ac //////////////////////////////////////////////////////////


// valeurs min, max et moyenne du signal ac
// valeurs utilisées pour bpm et spo2 donc struct
// je définis le struct
struct MinMaxMoy_ac { float mn, mx, moy; };
// la fonction retourne le struct MniMaxMoy_ac
MinMaxMoy_ac calc_minMaxMoy_ac(const float *t, uint16_t n) {
// t : tableau ac. MOYENNE DEJA LISSEE
// n : nbr elements du tableau (NMES)
  MinMaxMoy_ac s = {1023, 0, 0}; // min et max sont inversés pour qu'ils soient changés
  float somme = 0;
  // go over tableau. somme des amplitudes. trouver min et max
  for (uint16_t i = 0; i < n; i++) {
    somme += t[i];
    if (t[i] < s.mn) s.mn = t[i]; // changer min si trouve min plus bas
    if (t[i] > s.mx) s.mx = t[i]; // " max
  }
  s.moy = somme / n;
  return s;
}


// pouls ///////////////////////////////////////////////////////////////


// lisser signal avec moyenne mobile pour plus tard trouver pics
// utiliser pointers pour sauver mémoire
void moyenne_mobile(const uint16_t *tableau_in, float *tableau_out,
                    uint16_t taille_tableau, uint16_t taille_fenetre){
// const uint16_t *tableau_in : adresse 1ere case du tableau de unsigned integers. const pour pas modifier
// float *tableau_out : adresse 1ere case du tableau de sortie. fait de float pcq moyenne raraement un integer
      // si trop de place, arrondir la moyenne pour sortir des uint16_t
// uint16_t taille_tableau : nbr elements du tableau (NMES)
// uint16_t taille_fenetre : "fenetre" de la moyenne lisse


  uint16_t demi = taille_fenetre / 2; // nbr de pts de chaque bord du centre de la fenetre
  uint32_t somme_mm = 0; // somme nbrs dans fenetre. 32bits pour espace
  uint16_t debut=0, fin=0; // bornes fenetre. [debut, fin[


  for (uint16_t i=0; i < taille_tableau; i++){ // loop sur tous les points


    uint16_t nouveau_fin = min((uint16_t)(i + demi + 1), taille_tableau); // limite index de fin a taille tableau
    uint16_t nouveau_debut = (i > demi) ? i - demi : 0; // index debut est 0 si demi > i (centre fenetre)


    // "glissement" au lieu de refaire toutes les additions de la fenetre a chaqye point
    while (fin < nouveau_fin) somme_mm += tableau_in[fin++]; // lire valeur tableau puis incrementer fin.
    // fin exclus nouveau_fin donc arrete avant indexe taille_tableau qui est un de plus que l'index max
    while (debut < nouveau_debut) somme_mm -= tableau_in[debut++];


    tableau_out[i] = (float)somme_mm / (fin - debut); // moyenne pour tableau out
  }


}


// calculer frequence cardiaque en bpm
float frequence_cardiaque(const float*tableau_ac, uint16_t taille_tableau_ac, const MinMaxMoy_ac &s){


  float seuil = s.moy + 0.5 * (s.mx - s.moy); // test 0.5 (entre moyenne et pic max). peut modifier


  uint16_t nbr_pics = 0;
  int16_t premier = -1, dernier = -1; // pour noter indices 1er et dernier pics


  for (uint16_t i = 2; i < taille_tableau_ac - 2; i++) {


    if (tableau_ac[i] <= seuil) continue; // skip si sous seuil


    bool est_pic = true;
    for (uint8_t k = 1; k <= 2; k++) { // comparer aux voisins
      if (tableau_ac[i] <= tableau_ac[i - k] || tableau_ac[i] < tableau_ac[i + k]) { est_pic = false; break; }
    }
    if (!est_pic) continue;


    if (dernier >= 0 && (i - dernier) < DIST_MIN) continue; // s'assurer que distance entres pic ok


    // update pics et nbr
    if (premier < 0) premier = i;
    dernier = i;
    nbr_pics++;


  }  


  if (nbr_pics < 2) return 0;
  float duree_s = (dernier - premier) * PERIODE / 1000.0; // /cart entre indexes * peiode_acq/100
  return 60.0 * (nbr_pics - 1) / duree_s; //bpm
  // serait cool de print le nmbr de pics mesures (sait que plus accurate si plus grand)


}


// SPO2 ////////////////////////////////////////////////////////////


float calc_R(float dc_660, float dc_940, float ac_660, float ac_940) {
  return (ac_660 / dc_660) / (ac_940 / dc_940); // ratio
}


float calc_SPO2(float R) {
  return 110.0 - 25.0 * R;   // à calibrer
}


// tous les calculs //////////////////////////////////////////////////////


void faire_calculs(float moy_vis_dc, float moy_ir_dc,
                    const uint16_t *vis_ac, const uint16_t *ir_ac) {


  static float ac_lisse[NMES]; // reutilise entre ir et vis pour sauver espace. static pour stats


  // infra-rouge
  moyenne_mobile(ir_ac,  ac_lisse,  NMES, 3); // derniere variable: taille fenetre de la moyenne
  MinMaxMoy_ac s_ir = calc_minMaxMoy_ac(ac_lisse, NMES);
  float bpm = frequence_cardiaque(ac_lisse, NMES, s_ir);


  // visible
  moyenne_mobile(vis_ac, ac_lisse, NMES, 3);
  MinMaxMoy_ac s_vis = calc_minMaxMoy_ac(ac_lisse, NMES);


  // spo2
  float R = calc_R(moy_vis_dc, moy_ir_dc, s_vis.mx - s_vis.mn, s_ir.mx - s_ir.mn);
  float spo2 = calc_SPO2(R);


  Serial.print("bpm: ");   Serial.print(bpm);
  Serial.print("  SpO2: "); Serial.print(spo2); Serial.println(" %");




  FFT(1,2,3)


}


void setup() {
  Serial.begin(9600);
}


void loop() {
  //
  if ( (millis() - chrono) >= PERIODE ) { // si hit periode d'acquisition
    chrono = millis(); // 'reset' le chrono
    // analogRead donne une valeur entre [0,1023] pour representer [0,5] Volts
    // techniquement DC change lentement, mais si on a de la place on faire une moyenne pour eviter outliers causes par mouvement
    somme_vis_dc += analogRead(B_VIS_DC);
    somme_ir_dc  += analogRead(B_IR_DC);/
    tableau_vis_ac[idx] = analogRead(B_VIS_AC);
    tableau_ir_ac[idx] = analogRead(B_IR_AC);
    idx++;
  }


  if ( idx == NMES ) {
    idx = 0; // reset idx
    float moy_vis_dc = (float)somme_vis_dc / NMES;
    float moy_ir_dc  = (float)somme_ir_dc  / NMES;
    somme_vis_dc = 0; // reset sommes
    somme_ir_dc  = 0;
    faire_calculs(moy_vis_dc, moy_ir_dc, tableau_vis_ac, tableau_ir_ac);
  }
}
