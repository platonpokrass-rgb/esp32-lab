import sys
import numpy as np, pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import curve_fit

def model(t, Te, dT, tau):
    return Te + dT * np.exp(-t / tau)

d = pd.read_csv(sys.argv[1])
d["valid"] = (d.temp_ok == 1) & (d.temp_c != 85.0) & d.temp_c.notna()
g = d[d.valid].reset_index(drop=True)
i = g.temp_c.idxmax()
s = g.iloc[i:]
t = (s.elapsed_s - s.elapsed_s.iloc[0]).to_numpy()
T = s.temp_c.to_numpy()
p, cov = curve_fit(model, t, T, p0=[T[-1] - 0.5, T[0] - T[-1] + 0.5, 60], maxfev=20000)
e = np.sqrt(np.diag(cov))
res = T - model(t, *p)
dt = d.elapsed_s.diff().dropna()
print("точек: %d, отбраковано: %d, пропусков seq: %d" % (len(d), (~d.valid).sum(), (d.seq.diff().dropna() != 1).sum()))
print("интервал: среднее %.3f с, std %.3f с" % (dt.mean(), dt.std()))
print("T_среды = %.2f ± %.2f °C" % (p[0], e[0]))
print("перегрев = %.2f ± %.2f °C" % (p[1], e[1]))
print("tau = %.1f ± %.1f с, rms остатков %.3f °C" % (p[2], e[2], res.std()))

fig, (a, b) = plt.subplots(2, 1, sharex=True, figsize=(9, 7))
a.plot(g.elapsed_s, g.temp_c, ".", label="измерения")
tt = np.linspace(0, t[-1], 200)
a.plot(tt + s.elapsed_s.iloc[0], model(tt, *p), "r-", label="модель Ньютона-Рихмана")
a.set_ylabel("Температура, °C"); a.legend(); a.grid(True)
b.plot(d.elapsed_s, d.light_pct, color="tab:blue")
b.set_ylabel("Освещённость, %"); b.set_xlabel("Время, с"); b.grid(True)
fig.savefig("result.png", dpi=150)
