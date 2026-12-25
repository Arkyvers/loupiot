/* Le son du micro, ramené à 16 000 mesures par seconde (ce que l'oreille du PC attend) et rendu par paquets de 50 ms.
   Pris brut : l'enregistreur tout fait de Safari se bloque parfois dans une application d'écran d'accueil. */
registerProcessor("micro", class extends AudioWorkletProcessor {
  constructor() {
    super(); this.avance = this.somme = this.combien = this.valeur = this.rang = 0; this.paquet = new Int16Array(800); this.fini = false;
    this.port.onmessage = () => { this.fini = true; };
  }
  process([[canal]]) {
    for (const mesure of canal || []) {
      this.somme += mesure; this.combien++; this.avance += 16000;
      while (this.avance >= sampleRate) {
        this.avance -= sampleRate;
        if (this.combien) { this.valeur = Math.max(-1, Math.min(1, this.somme / this.combien)); this.somme = this.combien = 0; }
        this.paquet[this.rang++] = this.valeur * 32767;
        if (this.rang === 800) { this.port.postMessage(this.paquet); this.paquet = new Int16Array(800); this.rang = 0; }
      }
    }
    return !this.fini;
  }
});
