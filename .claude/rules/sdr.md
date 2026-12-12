---
paths:
  - "src/python/online/{sdr,capture,block_clock}.py"
---

# AntSDR and libiio

## AntSDR

- `AntSDR` lifecycle: connect + `find_device` in `__init__` (once); attr writes, TX
  waveform, buffers in `start()` so `close()` + `start()` = full reconfigure.
  `set_loopback()` works after construction, set before `start()` (stale-RX flush fails
  without a signal path).
- Known mismatch: `sdr.py` `start()` RX-live check tests absolute `>= 0.01`, not relative
  (0.01 normalized is unreachable through 40 dB pad at low RX gain).
- `sdr.start()` pins the `cf-ad9361-lpc` channel `sampling_frequency` to FS (I4b-2) so the
  stock `rx_fir_decimator` stays at factor 1.
- AD9361 limits: FS 2.083-61.44 MSPS (30.72 in 2R2T, see `hdl.md`), `rf_bandwidth`
  0.2-56 MHz. `SDR_TX_GAIN_DB` is the AD9361 `hardwaregain`, i.e. attenuation.
- `SDR_RX_MARGIN_PERIODS` (default 1): software frame sync needs >= 1; `start()` refuses 0
  there.

## libiio / `pylibiio` API notes (online path)

Verified against v0.x `iio.py`. **v0.x API only - libiio v1.x incompatible (blocks/streams), don't upgrade.**

- `iio.Buffer(dev, samples_count)`: `samples_count` in device **samples** (one I/Q pair
  = 4 bytes, both int16 channels), not int16 words. Byte size uses channels enabled **at
  creation** -> enable channels BEFORE creating the buffer.
- `buf.read()` = raw interleaved bytes in channel-index order (`voltage0`=I,
  `voltage1`=Q) -> `raw[0::2] + 1j*raw[1::2]`. RX normalization `/(2**11 - 1)` (12-bit
  ADC in int16 word); TX scales by `2**15 - 1`. RX conversion = `dsp.iq_from_raw`.
- `buf.write()` silently truncates to buffer size - assert returned byte count.
- **Every DMA buffer needs an even sample count.** Kernel rounds each transfer down to
  DMA bus width (`industrialio-buffer-dmaengine.c`, `round_down(bytes_used, align)`);
  both DMAs 64-bit, so 8 bytes = 2 I/Q samples. RX: odd count = two DMA transfers per
  `refill()`, last sample from the second (default /8 sawtooth: 129 x 707 = 91203, 1
  mismatch per block in the ramp check). TX, cyclic: odd chirp loses its last sample every
  loop, so TX repeats every P-1 (software sawtooth with odd `SWEEP_LEN`, e.g. T = 99.99
  us). `sdr.start()` rounds RX up to even and writes two copies of an odd chirp. Verified
  on hardware.
- No explicit buffer destroy, freed on GC (`__del__`). To recreate, `cancel()` + drop
  references first, else EBUSY (one buffer/device).
- `find_device()` / `find_channel()` return `None` silently on bad name - guard.
- Attr values must be **strings**; errors raise `OSError` with real errno (incl.
  `refill()` timeouts, `ctx.set_timeout(ms)` to adjust).
- **Kernel buffers make RX blocks stale by n-1 refills** (`dev.set_kernel_buffers_count(n)`,
  libiio default 4). All n queued at creation; each `refill()` re-queues held block
  and returns oldest full one. Loop slower than a block (always, in app): DMA idles,
  block from refill k captured over `[entry of refill k-n+1, + T_blk]` (measured with RX
  gain step at n = 1, 2, 4). Ready block's `refill()` + `read()` is pure transfer,
  ~12-14 ms for 730 kB (~55 MB/s); n = 1 adds full T_blk per loop. So `sdr.py` uses
  **`RX_KERNEL_BUFFERS = 2`** (one loop latency, processing still overlaps capture) and
  stamps blocks with **`online/block_clock.BlockClock`**: start = max(queue time, end of
  previous block), t = start + T_blk/2. Every refill must go through `_read_raw` or clock
  drifts off queue. Checked on board to +-5 ms (marker jitter: `hardwaregain` write
  lands in data 0-10 ms after call, depending on iiod load).
  Old sessions (n = 4) stamp read-return time, ~3 loops + transfer late.
  Live (fabric /8 + TDM, loopback): stale blocks after fabric enable 3 (n = 4) -> 1 (n = 2);
  CPI rate 29.6 -> 30.4/s; read return - stamp 108 -> 39 ms.
- Throughput: RX buffer = `(CHIRP_REPS + margin) * N_IF * 4 B` = 2.9 MB per CPI at 128 reps
  at full rate (software or fabric /1), a few frames/s over ~118 MB/s GbE. Fabric /8 cuts
  it to 365 kB: **up to ~30 CPIs/s in the GUI** (I5 exit), falling with detections, so
  host processing is the bound, not the link.

## Real board behaviour

### Measured on the bench (Part F cable loopback)

- MGC window: `SDR_RX_GAIN_DB` usable across [-90, +60] dB, defaults good.
- **Without injected noise CFAR misbehaves**: cable-loopback floor too low for the
  training estimator. That is what `SDR_LOOPBACK_NOISE_SNR_DB` is for.
- AD9361 tracking knobs on `ad9361-phy`: `calib_mode`, `bb_dc_offset_tracking_en`,
  `quadrature_tracking_en`. Defaults right. **Quadrature error = mirrored ghost target in
  the RD map**, not a DSP bug.

### Noise floor on real RF (TDM, fabric /8)

- **With TX on, RD floor is noise riding on the E200's own TX1 -> RX1 leak**, not
  receiver noise: ~14 dB over TX-off floor at TX 0 / RX 40, same with antennas or 50 ohm
  loads, moves 1:1 with leak (TX and RX gain; no compression at RX 40). So E200 TX power
  buys no SNR (TX -10 costs ~0.5-1 dB, -20 ~4 dB), every dB of loss between E200 and
  antenna costs a full dB of SNR, only gain outside the E200 raises SNR (LNA ahead of RX1,
  PA after TX1). Numbers: `hardware/bench_measurements.md`, "Leak floor".
- fc 5.725 GHz puts that floor 9 dB above 5.8 GHz: keep fc at 5.8.
