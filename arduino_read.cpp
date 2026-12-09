// arduino: acquisition seulement. python fait les calculs (fft, bpm, spo2)
// les valeurs sont envoyees par port serie, une ligne par mesure




// ports voltages photodiodes
#define B_VIS_DC A0
#define B_VIS_AC A1
#define B_IR_DC A2
#define B_IR_AC A3




// periode d'acquisition
#define PERIODE 50 // ms
// Peri. acq.: 50ms
// Freq. acq.: 20Hz
// fenetre d'analyse python: NMES * PERIODE = 200 * 50ms = 10s
// (python utilise le temps envoye par l'arduino, donc pas besoin de changer PERIODE ailleurs)




unsigned long chrono = 0; // millis() returns unsigned long




void setup() {
 Serial.begin(115200);
}




void loop() {
 if ( (millis() - chrono) >= PERIODE ) { // si hit periode d'acquisition
   chrono += PERIODE;




   unsigned long t = millis(); // temps de la mesure. axe du temps et la vraie freq d'acq
   uint16_t vis_dc = analogRead(B_VIS_DC);
   uint16_t vis_ac = analogRead(B_VIS_AC);
   uint16_t ir_dc  = analogRead(B_IR_DC);
   uint16_t ir_ac  = analogRead(B_IR_AC);




   Serial.print("t:");       Serial.print(t);
   Serial.print("\tvisDC:"); Serial.print(vis_dc);
   Serial.print("\tvisAC:"); Serial.print(vis_ac);
   Serial.print("\tirDC:");  Serial.print(ir_dc);
   Serial.print("\tirAC:");  Serial.println(ir_ac);
 }
}
