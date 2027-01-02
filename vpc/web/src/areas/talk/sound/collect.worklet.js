// Gathers the microphone's blocks of 128 samples into the 960 of one packet (20 ms at 48 kHz). It runs in the audio thread, is loaded by
// its address and copied as it is, so it is plain JavaScript without imports.
class Collect extends AudioWorkletProcessor {
  packet = new Float32Array(960);
  filled = 0;

  process([[block]]) {
    for (let from = 0; block && from < block.length;) {
      const take = Math.min(this.packet.length - this.filled, block.length - from);
      this.packet.set(block.subarray(from, from + take), this.filled);
      this.filled += take;
      from += take;
      if (this.filled === this.packet.length) {
        this.port.postMessage(this.packet, [this.packet.buffer]);
        this.packet = new Float32Array(960);
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor('collect', Collect);
