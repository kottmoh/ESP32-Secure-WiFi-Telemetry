# ESP32-C3 Secure Wi-Fi Command & Telemetry

**Embedded C • RV32I Assembly • AES-256-GCM / HKDF • four-layer PCB • 2.4 GHz RF engineering**

A standalone portfolio implementation of an authenticated local laptop-to-ESP32-C3 command and telemetry link, with a routed carrier-board design and reproducible radio-link analysis. The original project description identified C, RISC-V assembly and encrypted Wi-Fi communication; the original source was unavailable, so this repository is a new standalone implementation rather than a recovered copy of the earlier hardware project.

![System and protocol architecture](docs/architecture.svg)

## Verification status

| Evidence | Result |
|---|---|
| Host protocol regression | **14/14 passing** |
| Tamper test | All 240 single-bit modifications of a 30-byte command frame rejected |
| Assembly behavior | **10,005** byte-order cases and **50,030** sequential-counter cases using a source-level RV32I interpreter |
| Local TCP exchange | **520/520** successful responses (20 warmups; 500 timed), median 0.284 ms and p95 0.645 ms |
| C/RISC-V target build | **Blocked by host Windows DLL relocation error**; no flashed firmware or target execution claimed |
| PCB pin parity and routing graph | **25 parts, 20 nets, 74 connected pins, 2 intentionally NC, 325 segments, 40 vias** |
| Independent copper geometry | **58,665** foreign-net pairs checked; minimum conservative clearance 0.275 mm; zero below 0.20 mm; every named net one physical pad group |
| KiCad 9.0.7 native ERC/DRC and parity | **0 ERC errors/warnings, 0 DRC violations, 0 unconnected pads, 0 schematic/PCB parity issues**; both internal planes filled |
| RF performance | Analytical/synthetic only; no VNA, chamber, spectrum or over-air measurements |

Evidence: [unit tests](results/tests.log) · [assembly](results/assembly_check.json) · [localhost benchmark](results/loopback.json) · [build status](results/firmware_build_status.txt) · [PCB routing](results/pcb_audit.json) · [geometry check](results/pcb_geometry_check.json) · [KiCad ERC](results/native_erc.rpt) · [KiCad DRC and parity](results/native_drc.rpt).

## Protocol design

The firmware connects as a Wi-Fi station using the local network, opens a bounded TCP service and serves one client at a time. The laptop initiates a session. After fresh challenges, both sides derive separate client-to-server and server-to-client keys from a **unique, high-entropy 32-byte device PSK**. AES-GCM uses the full header as authenticated associated data (AAD).

| Field | Bytes | Meaning |
|---|---:|---|
| Magic | 2 | ASCII ST |
| Version | 1 | 1 |
| Type | 1 | 1 = command; 2 = response |
| Sequence | 4 | unsigned big-endian, starts at 1 |
| Payload length | 2 | 1–64 bytes |
| Reserved | 2 | must be zero |
| Ciphertext | 1–64 | encrypted payload |
| Tag | 16 | 128-bit GCM authentication tag |

The server sends **ST1S + 32 random bytes**; the client sends **ST1C + 32 random bytes**. HKDF-SHA-256 uses the concatenated server and client randomness as salt, the PSK as input keying material and the ASCII label esp32-c3-telemetry/v1 as info. The 64 output bytes are divided into two 32-byte keys. The 96-bit GCM nonce is eight zero bytes followed by the sequence in big-endian form. A key is used for only one direction; no reuse within a session. The sequence must match exactly the next value; each session permits at most 4,096 exchanges.

The server validates the header and frame length, then checks the GCM tag; only afterward does it update the counter and dispatch the command. Bad tags, replay/out-of-order frames, bad lengths, disconnects and timeouts terminate the session. No unauthenticated state change is allowed. Firmware calls standard Mbed TLS crypto, not experimental assembly encryption.

| Command bytes | Effect |
|---|---|
| 01 | Ping |
| 02 | Get state |
| 03 00 / 03 01 | Set demonstrator mode to 0 or 1 (RAM state only; no physical actuator) |

Responses are 10 bytes: status, command echo, mode, signed AP RSSI in dBm, unsigned big-endian millisecond uptime (wraps), and 16-bit session accepted count. The simulator uses -127 as unavailable RSSI, not a radio result. A one-byte command occupies 29 application bytes, a 10-byte response 38, excluding TCP/IP, Wi-Fi and handshake overhead.

### Assembly implementation

The ESP32-C3 uses a 32-bit RISC-V core. The two leaf routines in [wire_rv32.S](main/wire_rv32.S) implement:

- **wire_load_be32:** four unsigned byte loads, shifts and OR operations; supports unaligned input without a word load.
- **wire_seq_next:** increments the prior counter, rejects wrap-to-zero, and returns 1 iff the received value equals the expected next counter.

Both follow the C ABI, use caller-saved registers, and only rely on RV32I operations. The independent source interpreter exercises the actual assembly text; it is not an assembler, executable machine-code test, cycle benchmark, constant-time guarantee or target test. The C implementation also includes a deterministic Python-generated interoperability vector [vector.json](results/vector.json), checked by firmware before enabling networking when run on the target.

## Four-layer carrier PCB

![Routed carrier PCB](docs/pcb_layout.svg)

[Editable KiCad project](hardware/carrier.kicad_pro) · [Filled PCB](hardware/carrier.kicad_pcb) · [Native schematic](hardware/carrier.kicad_sch) · [BOM](results/pcb_bom.csv) · [Pin-level netlist](results/pcb_netlist.csv).

![Connected pin-level schematic](docs/schematic.svg)

Native KiCad exports: [schematic (zoomable)](docs/carrier.svg) · [top copper](docs/native_top.svg) · [internal ground](docs/native_ground.svg) · [internal 3.3 V plane](docs/native_power.svg) · [bottom copper](docs/native_bottom.svg).

The board is a 72 × 58 mm four-layer carrier. Top and bottom copper have routed signals and supply interconnects; internal layer 1 is assigned GND and internal layer 2 is assigned 3.3 V. The raw routing source has unfilled polygons; the final carrier.kicad_pcb has filled internal ground and power planes. Independent pad/trace checks verify the raw routed source. Native KiCad ERC, DRC and schematic parity additionally verify the final filled board. Clearance checks do not validate manufacturing tolerances, impedance, vendor land pattern suitability or actual thermal behavior.

**Antenna variants (one populated module at a time):**

| Variant | Antenna approach |
|---|---|
| ESP32-C3-WROOM-02 | Module's integrated PCB antenna projects beyond the upper board edge; keep the enclosure and cabling out of the antenna near field. |
| ESP32-C3-WROOM-02U | Common electrical land arrangement; use the module's U.FL-compatible connector and an approved external 2.4 GHz antenna. No carrier RF feed is routed. |

The common module footprint uses an 18 mm wide, 1.5 mm side-pad pitch arrangement derived from the documented pin geometry. The WROOM-02's nominal six-mm antenna section overhangs the top board edge; confirm exact vendor footprint, board support, solder stencil/EP windowing and 15 mm surrounding enclosure clearance before fabrication. The WROOM-02U does not use the onboard antenna and cannot operate as an antenna-diversity system on this carrier. Antenna feed, balun and module RF matching are internal to the selected module, not fabricated separately on this PCB.

### Electrical blocks

- Protected 7–12 V isolated DC input, 500 mA fuse and series Schottky reverse-polarity diode.
- TSR 1-2433 non-isolated 3.3 V / 1 A buck module; target design budget 0.60 A total. At 9 V input, 0.4 V assumed diode drop and 90% conversion efficiency, the estimated input current at 0.60 A output is 0.256 A.
- Local 10 µF / 100 nF bypass and 22 µF rail bulk; reset EN RC network (10 kΩ / 1 µF, nominal 10 ms), GPIO2/8/9 strap pull-ups and reset/boot switch headers.
- 3.3 V UART for programming/debug; 3.3 V I2C expansion with 4.7 kΩ pull-ups; general-purpose GPIO header; external 0–3.3 V analog input using 1 kΩ / 100 nF RC filter (nominal 1.59 kHz cutoff). ADC and expansion are hardware provisions, not implemented as sensor acquisition in the firmware.
- Power and antenna zones physically separated. Candidate layer arrangement requires the actual fabricator's stack-up and design rules. No mains connection, no USB differential interface, no motor power stage.

The routing script generates the raw native CAD; an independent checker parses it, measures conservative clearance across foreign-net track/via/pad object pairs and constructs a physical pad connectivity graph. KiCad 9.0.7 loaded the schematic, exported local draft footprint libraries, filled the internal planes and reported zero ERC, DRC and schematic-parity issues. These checks are scoped to the current CAD rules; they do not certify component land patterns, mask/stencil, RF, EMC or manufacturing. Review the library footprints and actual fab stack-up before purchasing or powering boards. No Gerbers are provided.

## RF and signal analysis

At 2.437 GHz (Wi-Fi channel 6 center), free-space wavelength is **123.02 mm**; a free-space quarter wavelength is **30.75 mm**. The simulated power budget follows ITU-R P.525 free-space attenuation, then a log-distance indoor extension.

    FSPL = 20 log10(4 π d f / c)
    Pr = Pt + Gt + Gr − Lcable − FSPL(1 m) − 10 n log10(d/1 m) − Lwall
    Noise = −174 + 10 log10(B) + NF

Assumptions: 15 dBm TX, 2 dBi AP receive antenna, 20 MHz bandwidth and 7 dB receiver noise figure, yielding −93.99 dBm nominal noise. PCB module gain is modeled at 0 dBi; the external antenna at 2 dBi with 0.6 dB feed loss. **These gains, powers, noise parameters, wall losses, shadowing spreads and −82 dBm threshold are modeling assumptions**, not guaranteed module specifications or compliance limits. An installed device must obey applicable EIRP and certification requirements.

![Calculated link budget](docs/link_budget.svg)

| Scenario | Path exponent n | Additional loss | lognormal spread |
|---|---:|---:|---:|
| Free space | 2.0 | 0 dB | 0 dB |
| Indoor | 3.0 | 6 dB | 6 dB |
| Obstructed | 3.5 | 12 dB | 8 dB |

For the modeled 10 m indoor case, PCB antenna mean RSSI is −59.18 dBm (34.80 dB SNR), external antenna −57.78 dBm (36.20 dB SNR). The 1.4 dB difference is an assumed net gain, not an experimental result.

![Shadowing and threshold sensitivity](docs/coverage.svg)

The probability curve models Gaussian shadowing around mean RSSI; it is not TCP delivery probability, measured coverage or the actual packet error rate. Interference, polarization, congestion, multipath delay spread, MCS selection, retries and installation geometry matter.

![Synthetic OFDM spectrum](docs/ofdm_spectrum.svg)

A transparent 64-point IFFT example generates 192 random QPSK OFDM symbols with 52 occupied tones, 20 MHz sample rate, 312.5 kHz subcarrier spacing and 16-sample cyclic prefix. The plotted relative DFT power is a synthetic baseband study, not a standards-compliant transmit spectrum or regulatory emission mask.

![Ideal QPSK AWGN error model](docs/qpsk.svg)

The ideal uncoded QPSK model uses BER = 0.5 erfc(sqrt(Eb/N0)) and an independent 512-bit packet approximation. It excludes Wi-Fi FEC, pilots, channel estimation, modulation adaptation and retries.

![Illustrative series-RLC matching response](docs/matching.svg)

For return loss S11 = −10 dB, reflection magnitude = 0.316, VSWR ≈ 1.925, and mismatch loss ≈ 0.458 dB. The illustrative 50 Ω series RLC response (5 nH and calculated 0.853 pF) demonstrates frequency sensitivity, not the impedance of either selected antenna. A VNA sweep and calibrated antenna radiation measurement are required for actual tuning.

[RF summary](results/rf_summary.json) · [link-budget sweep](results/link_budget.csv) · [OFDM data](results/ofdm_spectrum.csv) · [QPSK AWGN data](results/qpsk_awgn.csv).

## Build and reproduce

Use Python 3.11+ and ESP-IDF 5.5.x.

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python verify_assembly.py
python generate_vector.py
python benchmark.py
python rf_analysis.py
python hardware_gen.py
python verify_pcb.py
```

To regenerate the filled PCB and local footprint libraries, run native_finalize.py with the Python interpreter bundled with KiCad 9.0.7. Then from hardware/ run kicad-cli sch erc carrier.kicad_sch and kicad-cli pcb drc --schematic-parity carrier.kicad_pcb. The native checks were performed from that project folder.

For a local-only behavioral demonstration, generate a random 32-byte PSK and keep it in the TELEMETRY_PSK environment variable in both terminals; do not use the public deterministic test fixture. Start the simulator and run the CLI.

```bash
python simulator.py --port 8765
python client.py 127.0.0.1 status
```

To build firmware on an installed, functioning ESP-IDF toolchain:

```bash
idf.py set-target esp32c3
idf.py menuconfig
# Secure telemetry: enter your private SSID, password, unique PSK and TCP port.
idf.py build
# ONLY after hardware is reviewed and connected to a current-limited supply:
idf.py -p YOUR_SERIAL_PORT flash monitor
python client.py DEVICE_LOCAL_IP status
```

The target build was attempted using ESP-IDF 5.5.1 on Windows and stopped before compiler identification due to a DLL relocation error. Independent compiler/assembler invocations failed too. Therefore the firmware source, compiled binary, flash, target boot self-test and actual Wi-Fi exchange are not represented as tested. The Python protocol is tested independently.

The device refuses to listen when SSID or PSK configuration is empty. Wi-Fi passwords and PSKs configured in menuconfig are included in local build artifacts; do not commit sdkconfig, build outputs or real credentials. Use appropriate provisioning, secure storage and firmware security for real deployment.

### Security limits

This is an educational custom application protocol for a trusted local lab network, not an audited replacement for TLS. Fresh session keys mitigate cross-session replay provided challenge generation is sound. It does not provide forward secrecy, public-key device identity, remote attestation, resistance to physical extraction, traffic analysis, relay attacks or denial of service. The initial hellos are plaintext; possession of the secret is demonstrated by subsequent authenticated frames. Use TLS with vetted authentication, secure provisioning, firmware signing, flash encryption and a formal security review for production. Keep the prototype off the public internet.

## Engineering references

1. Espressif, [ESP32-C3-WROOM-02 / WROOM-02U datasheet](https://documentation.espressif.com/esp32-c3-wroom-02_datasheet_en.pdf), pin definition, module geometry and radio functionality.
2. Espressif, [ESP32-C3 hardware design guidelines — PCB layout](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32c3/pcb-layout-design.html), antenna placement, reference layers and keepout.
3. Espressif, [ESP-IDF ESP32-C3 random number generation](https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32c3/api-reference/system/random.html), entropy availability with radio enabled.
4. Espressif, [ESP-IDF v5.5 ESP32-C3 Kconfig reference](https://docs.espressif.com/projects/esp-idf/en/v5.5/esp32c3/api-reference/kconfig-reference.html), Mbed TLS GCM/HKDF configuration.
5. NIST, [SP 800-38D: Galois/Counter Mode](https://csrc.nist.gov/pubs/sp/800/38/d/final), authenticated encryption and nonce considerations.
6. IETF, [RFC 5869: HKDF](https://www.rfc-editor.org/info/rfc5869/), key extraction and expansion.
7. ITU-R, [P.525-5: Calculation of free-space attenuation](https://www.itu.int/rec/R-REC-P.525/en), free-space path loss.
8. TRACO Power, [TSR 1-2433 data sheet](https://www.traco-powers.com/files/89/tsr-1-2433.pdf), 3.3 V regulator specifications.
9. RISC-V International, [Unprivileged ISA specification](https://docs.riscv.org/reference/isa/unpriv/rv32.html), RV32I instructions.
10. J. G. Proakis and M. Salehi, *Digital Communications*, 5th ed., McGraw-Hill, 2008, AWGN modulation error models and OFDM fundamentals.

## Next verification milestones

1. Build on a functioning ESP-IDF 5.5 toolchain, confirm self-test, flash to ESP32-C3 development hardware and exercise commands with controlled test keys.
2. Review exact vendor land patterns, assembly openings and fabricator stack-up despite the passing native checks; review current paths, enclosure and antenna installation.
3. Measure rails and reset behavior with a current-limited isolated source; test Wi-Fi RSSI, packet success and latency over multiple orientations/distances. Provide calibration conditions and raw results.
4. Perform VNA / RF validation for the external antenna and measure real product performance. Test actual throughput, interference, RF exposure and regulatory compliance before considering deployment.

