# pulse_oximeter_polytechnique_project
Code for pulse oximetry engineering project. (Author: Florence Riverin)


The physical circuit filters and amplifies the red and infrared signals in the four signals used in this code: AC_red, DC_red, AC_ir, DC_ir.

arduino script reads the signals
python script computes and makes graphs (Fourier transform of AC signal, signals over time to represent pulsations)

The SpO2 curve is calibrated with a commerial oximeter

There is a script that does all the calculations on the arduino with a different method than the Fourier transform (Fourier transform is too heavy for the arduino we used), but less accurate.


I thank my teamates who were specialists of the other parts of the project, like the circuit, 3d modeling, logistics and redaction.
