"""Reproducible analytical RF study, no empirical RF measurements."""
from pathlib import Path
import math, random, csv, json
ROOT=Path(__file__).resolve().parent
D=ROOT/"docs"; R=ROOT/"results"; C=299792458; F=2.437e9
P=15; AP=2; NF=7; BW=20e6; NOISE=-174+10*math.log10(BW)+NF
VARIANTS={"PCB module":(0,0),"External dipole":(2,.6)}
SCENARIOS={"Free space":(2,0,0),"Indoor":(3,6,6),"Obstructed":(3.5,12,8)}
THRESHOLD=-82
def fspl(d):return 20*math.log10(4*math.pi*F*d/C)
def rssi(d,g,loss,n,wall):return P+g+AP-loss-fspl(1)-10*n*math.log10(d)-wall
def prob(mean,sigma,t):
    if sigma==0:return float(mean>=t)
    return .5*math.erfc((t-mean)/(math.sqrt(2)*sigma))
def mismatch(s11):
    g=10**(s11/20);return (1+g)/(1-g),-10*math.log10(1-g*g)
rows=[]
for scenario,(n,wall,sigma) in SCENARIOS.items():
    for antenna,(g,lost) in VARIANTS.items():
        for d in range(1,101):
            mean=rssi(d,g,lost,n,wall)
            rows.append(dict(scenario=scenario,antenna=antenna,distance_m=d,mean_rssi_dBm=mean,snr_dB=mean-NOISE,
                             probability_above_assumed_threshold=prob(mean,sigma,THRESHOLD)))
with (R/"link_budget.csv").open("w",newline="") as f:
    w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
summary={"frequency_GHz":F/1e9,"wavelength_mm":C/F*1000,"quarter_wave_free_space_mm":C/F*250,
         "assumed_tx_dBm":P,"assumed_ap_gain_dBi":AP,"noise_floor_dBm":NOISE,
         "threshold_dBm":THRESHOLD,"ten_meter_indoor":{},
         "mismatch_examples":{str(x):dict(zip(("VSWR","loss_dB"),mismatch(x))) for x in (-6,-10,-15,-20)}}
for a,(g,lost) in VARIANTS.items():
    mean=rssi(10,g,lost,3,6);summary["ten_meter_indoor"][a]={"mean_rssi_dBm":mean,"snr_dB":mean-NOISE,"probability_above_threshold":prob(mean,6,THRESHOLD)}
# Ideal normalized QPSK AWGN (uncoded, independent bit assumptions; not Wi-Fi PER).
ber=[]
for i in range(-4,21):
    b=.5*math.erfc(math.sqrt(10**(i/10)))
    ber.append((i,b,-math.expm1(512*math.log1p(-b))))
with (R/"qpsk_awgn.csv").open("w",newline="") as f:
    w=csv.writer(f);w.writerow(["eb_n0_dB","ideal_bit_error_rate","ideal_512bit_packet_error"]);w.writerows(ber)
# Analytic illustrative RLC resonance, normalized mismatch, not antenna EM simulation.
Z0=50; f0=2.437e9; L=5e-9; cap=1/((2*math.pi*f0)**2*L);r=50
match=[]
for i in range(201):
    f=2.3e9+i*1.5e6;w=2*math.pi*f
    z=complex(r,w*L-1/(w*cap));gamma=abs((z-Z0)/(z+Z0))
    match.append((f/1e9,20*math.log10(max(gamma,1e-6))))
summary["illustrative_rlc"]={"R_ohm":r,"L_nH":L*1e9,"C_pF":cap*1e12,"note":"Series RLC example only; not extracted antenna impedance"}
(R/"rf_summary.json").write_text(json.dumps(summary,indent=2)+"\n")
COL=["#007b92","#e58a21","#385cbe","#c34772","#26976e","#8a57bd"]
def chart(file,title,subtitle,series,xlim,ylim,xlabel,ylabel,xticks,yticks,fmtx=lambda x:f"{x:g}",fmty=lambda x:f"{x:g}"):
    W,H=1040,630; x0,y0,pw,ph=104,106,872,382
    xp=lambda x:x0+(x-xlim[0])/(xlim[1]-xlim[0])*pw
    yp=lambda y:y0+ph-(y-ylim[0])/(ylim[1]-ylim[0])*ph
    s=[f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><rect width="100%" height="100%" fill="#f5f8fa"/>',
       '<g font-family="Arial, sans-serif" fill="#173041">',
       f'<text x="48" y="46" font-size="25" font-weight="700">{title}</text><text x="48" y="75" font-size="14" fill="#516a7a">{subtitle}</text>',
       f'<rect x="{x0}" y="{y0}" width="{pw}" height="{ph}" fill="white" stroke="#90a6b3"/>',
       f'<defs><clipPath id="p"><rect x="{x0}" y="{y0}" width="{pw}" height="{ph}"/></clipPath></defs>']
    for t in xticks:s.extend([f'<line x1="{xp(t)}" y1="{y0}" x2="{xp(t)}" y2="{y0+ph}" stroke="#e1e8ec"/>',f'<text x="{xp(t)}" y="{y0+ph+23}" font-size="13" text-anchor="middle">{fmtx(t)}</text>'])
    for t in yticks:s.extend([f'<line x1="{x0}" y1="{yp(t)}" x2="{x0+pw}" y2="{yp(t)}" stroke="#e1e8ec"/>',f'<text x="{x0-12}" y="{yp(t)+4}" text-anchor="end" font-size="13">{fmty(t)}</text>'])
    for i,(lab,points) in enumerate(series):
        col=COL[i%len(COL)] if not lab.startswith("Threshold") else "#526775"
        dash=' stroke-dasharray="7 5"' if "External" in lab or lab.startswith("Threshold") else ""
        pts=" ".join(f"{xp(x):.2f},{yp(y):.2f}" for x,y in points)
        s.append(f'<polyline clip-path="url(#p)" points="{pts}" fill="none" stroke="{col}" stroke-width="2.7"{dash}/>')
        lx=105+(i%3)*296;ly=559+(i//3)*25
        s.append(f'<line x1="{lx}" y1="{ly}" x2="{lx+28}" y2="{ly}" stroke="{col}" stroke-width="3"{dash}/><text x="{lx+36}" y="{ly+4}" font-size="12">{lab}</text>')
    s.append(f'<text x="{x0+pw/2}" y="536" font-size="15" text-anchor="middle">{xlabel}</text><text transform="translate(26 {y0+ph/2}) rotate(-90)" font-size="15" text-anchor="middle">{ylabel}</text></g></svg>')
    (D/file).write_text("".join(s),encoding="utf-8")
series=[]
for scenario in SCENARIOS:
    for a in VARIANTS:
        series.append((f"{scenario} / {a}",[(x["distance_m"],x["mean_rssi_dBm"]) for x in rows if x["scenario"]==scenario and x["antenna"]==a]))
chart("link_budget.svg","2.437 GHz link budget","Modeled mean receiver power; no field measurements. 15 dBm TX, AP gain 2 dBi.",series,[1,100],[-120,-20],"Distance (m)","Mean received power (dBm)",[1,20,40,60,80,100],[-120,-100,-80,-60,-40,-20])
series=[(f"{s} / {a}",[(x["distance_m"],x["probability_above_assumed_threshold"]*100) for x in rows if x["scenario"]==s and x["antenna"]==a]) for s in ("Indoor","Obstructed") for a in VARIANTS]
chart("coverage.svg","Modeled reliability sensitivity","Lognormal shadowing, 6 / 8 dB sigma; probability of RSSI at or above -82 dBm, not packet success.",series,[1,100],[0,100],"Distance (m)","Probability (%)",[1,20,40,60,80,100],[0,20,40,60,80,100])
chart("qpsk.svg","Ideal uncoded QPSK in AWGN","Analytical bit and 512-bit packet errors; excludes Wi-Fi coding, channel estimation and MAC retries.",[("BER",[(x,math.log10(max(y,1e-12))) for x,y,_ in ber]),("Packet error (512 bits)",[(x,math.log10(max(z,1e-12))) for x,_,z in ber])],[-4,20],[-12,0],"Eb/N0 (dB)","Error probability (log scale)",[-4,0,4,8,12,16,20],[-12,-9,-6,-3,0],fmty=lambda x:f"10^{int(x)}")
chart("matching.svg","Illustrative 50-ohm matching sensitivity","Series RLC example (R=50 ohm, L=5 nH), not measured S11 or antenna EM simulation.",[("Analytical S11",match),("Threshold -10 dB",[(2.3,-10),(2.6,-10)])],[2.3,2.6],[-60,0],"Frequency (GHz)","S11 (dB)",[2.3,2.35,2.4,2.45,2.5,2.55,2.6],[-60,-50,-40,-30,-20,-10,0])
print(json.dumps(summary,indent=2))
# Synthetic OFDM spectrum, 64 tones / 52 populated, 20 MHz sample rate.
# Direct DFT/IFFT for transparency; no 802.11 preambles, pilots, FEC or RF effects.
import cmath
rng=random.Random(2026);N=64;K=256;CP=16;RATE=20e6
active=list(range(-26,0))+list(range(1,27))
fft_bins=list(range(-K//2,K//2))
power=[0.0]*K;papr=[]
weights=[[cmath.exp(-2j*math.pi*k*n/K) for n in range(N+CP)] for k in fft_bins]
phase=[[cmath.exp(2j*math.pi*k*n/N)/math.sqrt(N) for k in active] for n in range(N)]
for _ in range(192):
    qpsk=[complex(rng.choice((-1,1)),rng.choice((-1,1)))/math.sqrt(2) for k in active]
    wave=[sum(a*b for a,b in zip(row,qpsk)) for row in phase]
    frame=wave[-CP:]+wave
    p=[abs(x)**2 for x in frame];papr.append(10*math.log10(max(p)/(sum(p)/len(p))))
    for i,row in enumerate(weights):
        power[i]+=abs(sum(a*b for a,b in zip(row,frame)))**2
peak=max(power)
points=[(k*RATE/K/1e6,10*math.log10(max(v/peak,1e-12))) for k,v in zip(fft_bins,power)]
with (R/"ofdm_spectrum.csv").open("w",newline="") as f:
    cw=csv.writer(f);cw.writerow(["frequency_offset_MHz","relative_psd_dB"]);cw.writerows(points)
summary["ofdm_baseband"]={"sample_rate_MHz":RATE/1e6,"ifft_size":N,"active_tones":len(active),"cyclic_prefix_samples":CP,"spacing_kHz":RATE/N/1e3,"useful_symbol_us":N/RATE*1e6,"guard_interval_us":CP/RATE*1e6,"symbols":len(papr),"median_PAPR_dB":sorted(papr)[len(papr)//2],"maximum_PAPR_dB":max(papr)}
(R/"rf_summary.json").write_text(json.dumps(summary,indent=2)+"\n")
chart("ofdm_spectrum.svg","Synthetic 20 MHz OFDM spectrum","192 random QPSK OFDM symbols with 52 active tones and 16-sample cyclic prefix; normalized DFT power.",[("Simulated baseband PSD",points)],[-10,10],[-35,5],"Frequency offset (MHz)","Relative power (dB)",[-10,-5,0,5,10],[-35,-25,-15,-5,5])
