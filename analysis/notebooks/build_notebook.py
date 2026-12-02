"""Run this once to regenerate options_analysis.ipynb with correct nbformat structure."""
import nbformat

MD = nbformat.v4.new_markdown_cell
CD = nbformat.v4.new_code_cell

cells = []

# ── Section 0: title ──────────────────────────────────────────────────────────
cells.append(MD("""\
# Round 3 Options Analysis

VELVETFRUIT_EXTRACT is the underlying. VEV_XXXX are European call options with strikes 4000–6500.

**Sections:**
1. Data Loading
2. Underlying Price & Realized Volatility
3. Options Price Overview
4. Implied Volatility (Black-Scholes)
5. IV Smile & Surface
6. Greeks
7. Correlation Analysis
8. Trade Flow Analysis
9. HYDROGEL_PACK
10. Summary & Trading Insights
"""))

# ── Section 1: imports & constants ────────────────────────────────────────────
cells.append(CD("""\
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import seaborn as sns
from scipy.stats import norm
from scipy.optimize import brentq
import warnings
warnings.filterwarnings('ignore')

plt.rcParams.update({'figure.figsize': (14, 5), 'axes.grid': True, 'grid.alpha': 0.3})
sns.set_theme(style='whitegrid')

DATA_DIR = '../../data/ROUND_3'
DAYS = [0, 1, 2]

# TTE at round start (day 0, ts 0) = 8 trading days.
# Each day spans 1,000,000 timestamps.
# TTE (days)  = 8 - (day + timestamp / 1_000_000)
# TTE (years) = TTE_days / 252
TTE_AT_START = 8   # trading days to expiry at round start

STRIKES = [4000, 4500, 5000, 5100, 5200, 5300, 5400, 5500, 6000, 6500]
OPTION_COLS = [f'VEV_{k}' for k in STRIKES]
UNDERLYING  = 'VELVETFRUIT_EXTRACT'
R = 0.0   # risk-free rate (zero in competition)
print('Libraries loaded. Data dir:', DATA_DIR)
print(f'TTE at round start: {TTE_AT_START} trading days  ({TTE_AT_START/252:.5f} years)')
"""))

# ── Section 2: data loading ────────────────────────────────────────────────────
cells.append(MD("## 1. Data Loading"))

cells.append(CD("""\
def load_prices(days=DAYS):
    frames = []
    for d in days:
        df = pd.read_csv(f'{DATA_DIR}/prices_ROUND_3_day_{d}.csv', sep=';')
        frames.append(df)
    return pd.concat(frames, ignore_index=True)

def load_trades(days=DAYS):
    frames = []
    for d in days:
        df = pd.read_csv(f'{DATA_DIR}/trades_ROUND_3_day_{d}.csv', sep=';')
        df['day'] = d
        frames.append(df)
    return pd.concat(frames, ignore_index=True)

raw    = load_prices()
trades = load_trades()

# Absolute timestamp across the whole round
raw['abs_ts'] = raw['day'] * 1_000_000 + raw['timestamp']

# TTE: 8 trading days at day 0 ts 0, counts down as the round progresses
raw['tte_days']  = TTE_AT_START - (raw['day'] + raw['timestamp'] / 1_000_000)
raw['tte_years'] = raw['tte_days'] / 252

print(f'Price rows: {len(raw):,}  |  Trade rows: {len(trades):,}')
print(f'Products: {sorted(raw["product"].unique())}')
print(f'TTE range: {raw["tte_days"].max():.2f} -> {raw["tte_days"].min():.4f} trading days')
print(raw[['day','timestamp','product','mid_price','tte_days','tte_years']].head(8))
"""))

cells.append(CD("""\
# Pivot to wide format: one row per (abs_ts, day, timestamp), columns = products
wide = raw.pivot_table(
    index=['abs_ts','day','timestamp','tte_days','tte_years'],
    columns='product', values='mid_price'
).reset_index()
wide.columns.name = None
wide = wide.sort_values('abs_ts').reset_index(drop=True)

# Bid-ask spread per product
spread_df = raw.copy()
spread_df['spread'] = spread_df['ask_price_1'] - spread_df['bid_price_1']
mean_spread = spread_df.groupby('product')['spread'].mean().sort_values()
print('Mean bid-ask spreads by product:')
print(mean_spread.to_string())
"""))

# ── Section 3: underlying ─────────────────────────────────────────────────────
cells.append(MD("## 2. Underlying Price & Realized Volatility"))

cells.append(CD("""\
S = wide[['abs_ts','day','tte_days','tte_years', UNDERLYING]].dropna().copy()
S.rename(columns={UNDERLYING: 'S'}, inplace=True)

fig, axes = plt.subplots(1, 3, figsize=(18, 4))
for ax, day in zip(axes, DAYS):
    d = S[S['day'] == day]
    ax.plot(d['abs_ts'], d['S'], lw=0.8)
    ax.set_title(f'Day {day} – VELVETFRUIT_EXTRACT price')
    ax.set_xlabel('Absolute timestamp')
    ax.set_ylabel('Mid price')
plt.tight_layout()
plt.show()

print(S.groupby('day')['S'].describe().round(2))
"""))

cells.append(CD("""\
# Log returns (per tick) -> realized vol
S['log_ret'] = np.log(S['S']).diff()

# Rolling realized vol: window = 200 ticks, annualised at 252 days/yr
# Each day has ~10,000 ticks (timestamps 0..999900 in steps of 100)
TICKS_PER_DAY = 10_000
window = 200
S['rvol_rolling'] = (
    S['log_ret'].rolling(window).std()
    * np.sqrt(TICKS_PER_DAY * 252)
)

fig, axes = plt.subplots(2, 1, figsize=(16, 8), sharex=False)
axes[0].plot(S['abs_ts'], S['S'], lw=0.8, color='steelblue')
axes[0].set_title('VELVETFRUIT_EXTRACT – Price (full round)')
axes[0].set_ylabel('Price')

axes[1].plot(S['abs_ts'], S['rvol_rolling'], lw=0.8, color='tomato')
axes[1].set_title(f'Rolling Realized Volatility (window={window} ticks, annualised)')
axes[1].set_ylabel('Annualised Realised Vol')
axes[1].yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1))

for ax in axes:
    for b in [1_000_000, 2_000_000]:
        ax.axvline(b, color='grey', lw=0.8, ls='--')
plt.tight_layout()
plt.show()

for day in DAYS:
    rv = S[S['day'] == day]['log_ret'].std() * np.sqrt(TICKS_PER_DAY * 252)
    print(f'  Day {day} realised vol (annualised): {rv:.1%}')
"""))

cells.append(CD("""\
# Returns distribution: check for fat tails vs. normal
fig, axes = plt.subplots(1, 3, figsize=(18, 4))
for ax, day in zip(axes, DAYS):
    rets = S[S['day'] == day]['log_ret'].dropna()
    ax.hist(rets, bins=80, color='steelblue', edgecolor='none', density=True, alpha=0.8)
    mu, sig = rets.mean(), rets.std()
    x = np.linspace(rets.min(), rets.max(), 300)
    ax.plot(x, norm.pdf(x, mu, sig), 'r-', lw=1.5, label='Normal fit')
    ax.set_title(f'Day {day} log-return distribution')
    ax.set_xlabel('Log return')
    kurt = rets.kurtosis()
    ax.text(0.05, 0.95, f'Kurt={kurt:.2f}\\nσ={sig:.5f}',
            transform=ax.transAxes, va='top', fontsize=9,
            bbox=dict(fc='white', alpha=0.7))
    ax.legend(fontsize=8)
plt.suptitle('Log-return distributions (excess kurtosis -> fat tails)')
plt.tight_layout()
plt.show()
"""))

# ── Section 4: options overview ───────────────────────────────────────────────
cells.append(MD("## 3. Options Price Overview"))

cells.append(CD("""\
opt_cols_present = [c for c in OPTION_COLS if c in wide.columns]

fig, axes = plt.subplots(2, 5, figsize=(22, 8))
axes = axes.flatten()
for ax, col in zip(axes, opt_cols_present):
    strike = int(col.split('_')[1])
    d = wide[['abs_ts', col]].dropna()
    ax.plot(d['abs_ts'], d[col], lw=0.7)
    for b in [1_000_000, 2_000_000]:
        ax.axvline(b, color='grey', lw=0.8, ls='--')
    ax.set_title(f'VEV_{strike}')
    ax.set_xlabel('Abs TS')
    ax.set_ylabel('Mid price')
plt.suptitle('Option mid-prices across Round 3', fontsize=14)
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Moneyness view: intrinsic vs. time value at each snapshot
opt_snap = wide[['abs_ts','day','tte_days','tte_years', UNDERLYING] + opt_cols_present].dropna(subset=[UNDERLYING]).copy()
opt_snap.rename(columns={UNDERLYING: 'S'}, inplace=True)

for col in opt_cols_present:
    strike = int(col.split('_')[1])
    opt_snap[f'intrinsic_{col}'] = np.maximum(opt_snap['S'] - strike, 0)
    opt_snap[f'tv_{col}'] = opt_snap[col] - opt_snap[f'intrinsic_{col}']

print('Sample intrinsic vs market price (day 0, first snapshot):')
row0 = opt_snap[opt_snap['day'] == 0].iloc[0]
print(f'  Underlying S = {row0["S"]:.1f}')
print(f'  {"Strike":>8}  {"Market":>8}  {"Intrinsic":>10}  {"TimeValue":>10}')
for col in opt_cols_present:
    K = int(col.split('_')[1])
    print(f'  {K:>8}  {row0.get(col, float("nan")):>8.2f}  {row0.get(f"intrinsic_{col}", float("nan")):>10.2f}  {row0.get(f"tv_{col}", float("nan")):>10.2f}')
"""))

cells.append(CD("""\
# Time value evolution for near-ATM options
atm_options = ['VEV_5200', 'VEV_5300', 'VEV_5400']
fig, axes = plt.subplots(1, 3, figsize=(18, 5))
for ax, col in zip(axes, atm_options):
    if col not in opt_snap.columns:
        continue
    d = opt_snap[['abs_ts', col, f'tv_{col}']].dropna()
    ax.plot(d['abs_ts'], d[col], label='Market price', lw=0.8)
    ax.plot(d['abs_ts'], d[f'tv_{col}'], label='Time value', lw=0.8, ls='--')
    for b in [1_000_000, 2_000_000]:
        ax.axvline(b, color='grey', lw=0.8, ls='--')
    ax.set_title(col)
    ax.legend(fontsize=8)
    ax.set_xlabel('Abs TS')
plt.suptitle('Market price vs. time value (near-ATM options)')
plt.tight_layout()
plt.show()
"""))

# ── Section 5: Black-Scholes IV ───────────────────────────────────────────────
cells.append(MD("""\
## 4. Implied Volatility (Black-Scholes)

We assume European calls, r=0.
TTE starts at **8 trading days** at round start and counts down continuously.
`TTE (years) = tte_days / 252` — Black-Scholes then gives IV in standard annualised form.
"""))

cells.append(CD("""\
def bs_call_price(S, K, T, r, sigma):
    \"\"\"Black-Scholes call price. T in years.\"\"\"
    if T <= 0 or sigma <= 0:
        return max(S - K, 0.0)
    sqrtT = np.sqrt(T)
    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * sqrtT)
    d2 = d1 - sigma * sqrtT
    return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)

def implied_vol(market_price, S, K, T, r=0.0, tol=1e-6):
    \"\"\"Brent solver for IV. Returns np.nan if unsolvable.\"\"\"
    intrinsic = max(S - K * np.exp(-r * T), 0.0) if T > 0 else max(S - K, 0.0)
    if market_price <= intrinsic + tol or T <= 1e-8:
        return np.nan
    try:
        return brentq(
            lambda sig: bs_call_price(S, K, T, r, sig) - market_price,
            1e-6, 20.0, xtol=tol, maxiter=200
        )
    except Exception:
        return np.nan

# Self-check
_p = bs_call_price(5250, 5300, 8/252, 0, 0.20)
_iv = implied_vol(_p, 5250, 5300, 8/252)
print(f'Self-check: BS price={_p:.4f}, recovered IV={_iv:.4f} (expect 0.20)')
"""))

cells.append(CD("""\
# Compute IV for every snapshot x strike (subsample every 10 ticks for speed)
iv_records = []
snap_sub = opt_snap.iloc[::10].copy()

for _, row in snap_sub.iterrows():
    S_val = row['S']
    T = row['tte_years']   # already in years
    if np.isnan(S_val) or S_val <= 0 or T <= 0:
        continue
    for col in opt_cols_present:
        K = int(col.split('_')[1])
        price = row.get(col, np.nan)
        if np.isnan(price) or price <= 0:
            continue
        iv = implied_vol(price, S_val, K, T, R)
        iv_records.append({
            'abs_ts':    row['abs_ts'],
            'day':       row['day'],
            'tte_days':  row['tte_days'],
            'tte_years': T,
            'strike':    K,
            'S':         S_val,
            'market_price': price,
            'moneyness': np.log(S_val / K),
            'iv':        iv,
        })

iv_df = pd.DataFrame(iv_records).dropna(subset=['iv'])
print(f'IV records: {len(iv_df):,}')
print(iv_df.groupby('strike')['iv'].describe().round(4))
"""))

# ── Section 6: IV smile & surface ────────────────────────────────────────────
cells.append(MD("## 5. IV Smile & Surface"))

cells.append(CD("""\
# Smile per day: median IV per strike per day
smile = iv_df.groupby(['day','strike'])['iv'].median().reset_index()

colors = ['steelblue', 'tomato', 'seagreen']
fig, ax = plt.subplots(figsize=(12, 5))
for day, color in zip(DAYS, colors):
    d = smile[smile['day'] == day]
    ax.plot(d['strike'], d['iv'], marker='o', label=f'Day {day}', color=color, lw=1.5)
ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1))
ax.set_xlabel('Strike')
ax.set_ylabel('Implied Volatility (annualised)')
ax.set_title('IV Smile — median per strike per day')
ax.legend()
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Smile vs. log-moneyness: more intuitive for comparing across underlying levels
smile_m = iv_df.groupby(['day','strike']).agg(
    iv_med=('iv','median'),
    moneyness_med=('moneyness','median')
).reset_index()

fig, ax = plt.subplots(figsize=(12, 5))
for day, color in zip(DAYS, colors):
    d = smile_m[smile_m['day'] == day].sort_values('moneyness_med')
    ax.plot(d['moneyness_med'], d['iv_med'], marker='o', label=f'Day {day}', color=color, lw=1.5)
ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1))
ax.set_xlabel('Log-moneyness  log(S/K)  [+ve = ITM call]')
ax.set_ylabel('Implied Volatility (annualised)')
ax.set_title('IV Smile vs. Log-Moneyness')
ax.axvline(0, color='grey', ls='--', lw=0.8, label='ATM')
ax.legend()
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# IV surface heatmap: strike (Y) vs. time bucket (X)
iv_df['ts_bucket'] = pd.cut(iv_df['abs_ts'], bins=30, labels=False)
surface = iv_df.groupby(['ts_bucket','strike'])['iv'].median().unstack('strike')

fig, ax = plt.subplots(figsize=(14, 6))
sns.heatmap(surface.T, ax=ax, cmap='RdYlGn_r', fmt='.2f',
            cbar_kws={'label': 'IV (annualised)'})
ax.set_title('IV Surface — strike (Y) vs. time bucket (X, 0=start, 29=end)')
ax.set_xlabel('Time bucket')
ax.set_ylabel('Strike')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# IV time series per strike
fig, axes = plt.subplots(2, 5, figsize=(22, 8))
axes = axes.flatten()
for ax, strike in zip(axes, STRIKES):
    d = iv_df[iv_df['strike'] == strike].sort_values('abs_ts')
    if d.empty:
        ax.set_visible(False)
        continue
    ax.plot(d['abs_ts'], d['iv'], lw=0.7)
    for b in [1_000_000, 2_000_000]:
        ax.axvline(b, color='grey', lw=0.8, ls='--')
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1))
    ax.set_title(f'K={strike}')
    ax.set_xlabel('Abs TS')
plt.suptitle('Implied Volatility over time, by strike', fontsize=13)
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# IV term structure: how does IV evolve as TTE shrinks? (near-ATM strikes)
print('IV vs. TTE for near-ATM strikes (binned by TTE):')
for K in [5200, 5300, 5400]:
    d = iv_df[iv_df['strike'] == K].sort_values('tte_days')
    if d.empty:
        continue
    d['tte_bin'] = pd.cut(d['tte_days'], bins=8)
    ts = d.groupby('tte_bin', observed=True)['iv'].median()
    print(f'\\n  K={K}:')
    for interval, val in ts.items():
        print(f'    TTE {interval}: IV={val:.2%}')
"""))

# ── Section 7: Greeks ─────────────────────────────────────────────────────────
cells.append(MD("## 6. Greeks"))

cells.append(CD("""\
def bs_greeks(S, K, T, r, sigma):
    \"\"\"Delta, gamma, vega, theta for a European call.\"\"\"
    if T <= 0 or sigma <= 0:
        return {'delta': float(S > K), 'gamma': 0.0, 'vega': 0.0, 'theta': 0.0}
    sqrtT = np.sqrt(T)
    d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * sqrtT)
    d2 = d1 - sigma * sqrtT
    delta = norm.cdf(d1)
    gamma = norm.pdf(d1) / (S * sigma * sqrtT)
    vega  = S * norm.pdf(d1) * sqrtT          # per unit of vol
    theta = (-(S * norm.pdf(d1) * sigma) / (2 * sqrtT)
             - r * K * np.exp(-r * T) * norm.cdf(d2)) / 252  # per calendar day
    return {'delta': delta, 'gamma': gamma, 'vega': vega, 'theta': theta}

greek_rows = []
for _, row in iv_df.iterrows():
    g = bs_greeks(row['S'], row['strike'], row['tte_years'], R, row['iv'])
    greek_rows.append({**row.to_dict(), **g})
greek_df = pd.DataFrame(greek_rows)

print('Greek summary by strike (medians):')
print(greek_df.groupby('strike')[['delta','gamma','vega','theta']].median().round(4).to_string())
"""))

cells.append(CD("""\
# Delta vs. time for near-ATM options (overlaid with underlying price)
fig, axes = plt.subplots(1, 3, figsize=(18, 5))
for ax, K in zip(axes, [5200, 5300, 5400]):
    d = greek_df[greek_df['strike'] == K].sort_values('abs_ts')
    if d.empty:
        continue
    ax.plot(d['abs_ts'], d['delta'], lw=0.7, label='Delta')
    ax_r = ax.twinx()
    ax_r.plot(d['abs_ts'], d['S'], lw=0.7, color='orange', alpha=0.5, label='Underlying')
    ax_r.set_ylabel('S', color='orange')
    for b in [1_000_000, 2_000_000]:
        ax.axvline(b, color='grey', lw=0.8, ls='--')
    ax.set_title(f'Delta – K={K}')
    ax.set_xlabel('Abs TS')
    ax.set_ylabel('Delta')
    ax.legend(loc='upper left', fontsize=8)
plt.suptitle('Option Delta vs. time (vs. underlying price)')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Theta: time decay per calendar day
fig, ax = plt.subplots(figsize=(12, 5))
theta_summary = greek_df.groupby(['day','strike'])['theta'].median().reset_index()
for day, color in zip(DAYS, colors):
    d = theta_summary[theta_summary['day'] == day]
    ax.plot(d['strike'], d['theta'], marker='o', label=f'Day {day}', color=color, lw=1.5)
ax.set_xlabel('Strike')
ax.set_ylabel('Theta (price decay per calendar day)')
ax.set_title('Theta by Strike and Day')
ax.legend()
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Gamma: curvature — peaks near ATM, spikes as expiry approaches
fig, ax = plt.subplots(figsize=(12, 5))
gamma_summary = greek_df.groupby(['day','strike'])['gamma'].median().reset_index()
for day, color in zip(DAYS, colors):
    d = gamma_summary[gamma_summary['day'] == day]
    ax.plot(d['strike'], d['gamma'], marker='o', label=f'Day {day}', color=color, lw=1.5)
ax.set_xlabel('Strike')
ax.set_ylabel('Gamma')
ax.set_title('Gamma by Strike and Day (peaks near ATM, accelerates at expiry)')
ax.legend()
plt.tight_layout()
plt.show()
"""))

# ── Section 8: correlations ───────────────────────────────────────────────────
cells.append(MD("## 7. Correlation Analysis"))

cells.append(CD("""\
# Price-level correlations
all_cols = [UNDERLYING, 'HYDROGEL_PACK'] + opt_cols_present
present  = [c for c in all_cols if c in wide.columns]

corr_price = wide[present].corr()
fig, ax = plt.subplots(figsize=(12, 10))
sns.heatmap(corr_price, ax=ax, cmap='RdBu_r', center=0,
            annot=True, fmt='.2f', linewidths=0.5, vmin=-1, vmax=1)
ax.set_title('Price-level correlation matrix (all products)')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Return-level correlations (more meaningful for trading)
ret_df   = wide[present].pct_change().dropna()
corr_ret = ret_df.corr()

fig, ax = plt.subplots(figsize=(12, 10))
sns.heatmap(corr_ret, ax=ax, cmap='RdBu_r', center=0,
            annot=True, fmt='.2f', linewidths=0.5, vmin=-1, vmax=1)
ax.set_title('Return correlation matrix (1-tick % changes)')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Option price vs. underlying scatter (expect convex, increasing)
fig, axes = plt.subplots(2, 5, figsize=(22, 8))
axes = axes.flatten()
for ax, col in zip(axes, opt_cols_present):
    K = int(col.split('_')[1])
    d = wide[[UNDERLYING, col]].dropna()
    ax.scatter(d[UNDERLYING], d[col], s=1, alpha=0.3)
    ax.set_xlabel('S (underlying)')
    ax.set_ylabel('Option price')
    ax.set_title(f'K={K}')
plt.suptitle('Option price vs. underlying (convex for calls)')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# Rolling 500-tick correlation between underlying and near-ATM option
target_opt = 'VEV_5300' if 'VEV_5300' in wide.columns else opt_cols_present[4]
pair = wide[[UNDERLYING, target_opt]].dropna()
rolling_corr = pair[UNDERLYING].rolling(500).corr(pair[target_opt])

fig, ax = plt.subplots(figsize=(14, 4))
ax.plot(pair.index, rolling_corr, lw=0.8)
ax.set_title(f'Rolling 500-tick correlation: {UNDERLYING} vs. {target_opt}')
ax.set_ylabel('Correlation')
ax.set_xlabel('Row index')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# IV correlation across strikes: do implied vols move together?
iv_wide  = iv_df.pivot_table(index='abs_ts', columns='strike', values='iv').dropna(axis=1, thresh=100)
corr_iv  = iv_wide.corr()

fig, ax = plt.subplots(figsize=(10, 8))
sns.heatmap(corr_iv, ax=ax, cmap='RdBu_r', center=0,
            annot=True, fmt='.2f', linewidths=0.5, vmin=-1, vmax=1)
ax.set_title('IV correlation across strikes (vol surface stickiness)')
plt.tight_layout()
plt.show()
"""))

# ── Section 9: trade flow ─────────────────────────────────────────────────────
cells.append(MD("## 8. Trade Flow Analysis"))

cells.append(CD("""\
print('Trade counts by symbol and day:')
print(trades.groupby(['day','symbol']).size().unstack(fill_value=0).to_string())
print()
print('Trade volume (qty) by symbol and day:')
print(trades.groupby(['day','symbol'])['quantity'].sum().unstack(fill_value=0).to_string())
print()
print('Price stats per symbol:')
print(trades.groupby('symbol')['price'].describe().round(2).to_string())
"""))

cells.append(CD("""\
# Mark trade timestamp as abs_ts
trades['abs_ts'] = trades['day'] * 1_000_000 + trades['timestamp']

# For each option trade, find market mid-price at that moment
opt_trades = trades[trades['symbol'].str.startswith('VEV_')].copy()
if not opt_trades.empty:
    wide_abs = wide['abs_ts'].values  # for searchsorted

    def get_mid(abs_ts, col):
        idx = min(np.searchsorted(wide_abs, abs_ts), len(wide) - 1)
        return wide.iloc[idx].get(col, np.nan)

    opt_trades['mid_at_trade'] = opt_trades.apply(
        lambda r: get_mid(r['abs_ts'], r['symbol']), axis=1
    )
    opt_trades['price_vs_mid'] = opt_trades['price'] - opt_trades['mid_at_trade']
    print('Trade price vs. mid (negative = bought below mid, positive = above):')
    print(opt_trades.groupby('symbol')['price_vs_mid'].describe().round(3).to_string())
"""))

cells.append(CD("""\
# Trade timeline: all products, bubble size = quantity
fig, axes = plt.subplots(len(DAYS), 1, figsize=(16, 10), sharex=False)
for ax, day in zip(axes, DAYS):
    day_trades = trades[trades['day'] == day]
    for sym in day_trades['symbol'].unique():
        t = day_trades[day_trades['symbol'] == sym]
        ax.scatter(t['timestamp'], t['price'], s=t['quantity']*2, label=sym, alpha=0.7)
    ax.set_title(f'Day {day} – All trades (bubble size proportional to quantity)')
    ax.set_xlabel('Timestamp')
    ax.set_ylabel('Trade price')
    ax.legend(fontsize=7, ncol=3, loc='upper right')
plt.tight_layout()
plt.show()
"""))

cells.append(CD("""\
# IV at which option trades actually occurred
trade_iv_rows = []
for _, row in opt_trades.iterrows():
    sym = row['symbol']
    K   = int(sym.split('_')[1])
    tte_days = TTE_AT_START - (row['day'] + row['timestamp'] / 1_000_000)
    T   = max(tte_days / 252, 1e-8)
    idx = min(np.searchsorted(wide['abs_ts'].values, row['abs_ts']), len(wide) - 1)
    S_val = wide.iloc[idx].get(UNDERLYING, np.nan)
    if np.isnan(S_val):
        continue
    iv = implied_vol(row['price'], S_val, K, T, R)
    trade_iv_rows.append({
        'day': row['day'], 'abs_ts': row['abs_ts'],
        'strike': K, 'trade_price': row['price'],
        'quantity': row['quantity'], 'S': S_val,
        'tte_days': tte_days, 'iv': iv
    })

trade_iv_df = pd.DataFrame(trade_iv_rows).dropna(subset=['iv'])
if not trade_iv_df.empty:
    print('IV at which options traded:')
    print(trade_iv_df.groupby('strike')['iv'].describe().round(4).to_string())
"""))

cells.append(CD("""\
# Trade IV vs. market smile comparison
if not trade_iv_df.empty:
    fig, ax = plt.subplots(figsize=(12, 5))
    market_smile = iv_df.groupby('strike')['iv'].median()
    ax.plot(market_smile.index, market_smile.values, 'o-', label='Market mid IV', lw=2)
    ax.scatter(trade_iv_df['strike'], trade_iv_df['iv'],
               s=trade_iv_df['quantity'] * 10, alpha=0.6, color='tomato',
               label='Traded IV (size prop. qty)', zorder=5)
    ax.yaxis.set_major_formatter(mtick.PercentFormatter(xmax=1))
    ax.set_xlabel('Strike')
    ax.set_ylabel('Implied Volatility')
    ax.set_title('Market IV Smile vs. IV at Which Trades Occurred')
    ax.legend()
    plt.tight_layout()
    plt.show()
"""))

# ── Section 10: HYDROGEL_PACK ─────────────────────────────────────────────────
cells.append(MD("## 9. HYDROGEL_PACK Analysis"))

cells.append(CD("""\
HP = 'HYDROGEL_PACK'
if HP in wide.columns:
    hp_df = wide[['abs_ts','day', HP]].dropna()

    fig, axes = plt.subplots(1, 2, figsize=(16, 5))
    axes[0].plot(hp_df['abs_ts'], hp_df[HP], lw=0.8, color='purple')
    for b in [1_000_000, 2_000_000]:
        axes[0].axvline(b, color='grey', lw=0.8, ls='--')
    axes[0].set_title('HYDROGEL_PACK price')
    axes[0].set_ylabel('Mid price')

    combined = wide[['abs_ts', UNDERLYING, HP]].dropna()
    axes[1].scatter(combined[UNDERLYING], combined[HP], s=1, alpha=0.3, color='purple')
    corr_val = combined[[UNDERLYING, HP]].corr().iloc[0, 1]
    axes[1].set_xlabel('VELVETFRUIT_EXTRACT')
    axes[1].set_ylabel('HYDROGEL_PACK')
    axes[1].set_title(f'Price correlation: {corr_val:.4f}')
    plt.tight_layout()
    plt.show()

    for day in DAYS:
        rets = hp_df[hp_df['day'] == day][HP].pct_change().dropna()
        rv = rets.std() * np.sqrt(TICKS_PER_DAY * 252)
        print(f'  HP Day {day} realised vol (annualised): {rv:.2%}')
else:
    print('HYDROGEL_PACK not found in data.')
"""))

cells.append(CD("""\
hp_trades = trades[trades['symbol'] == HP]
print(f'HYDROGEL_PACK trade count: {len(hp_trades)}')
if not hp_trades.empty:
    print(hp_trades[['day','timestamp','price','quantity']].describe().round(2))
    fig, ax = plt.subplots(figsize=(14, 4))
    for day, color in zip(DAYS, colors):
        d = hp_trades[hp_trades['day'] == day]
        ax.scatter(d['abs_ts'], d['price'], s=d['quantity'] * 3, alpha=0.7,
                   label=f'Day {day}', color=color)
    ax.set_title('HYDROGEL_PACK trades')
    ax.set_xlabel('Abs TS')
    ax.set_ylabel('Trade price')
    ax.legend()
    plt.tight_layout()
    plt.show()
"""))

# ── Section 11: summary ───────────────────────────────────────────────────────
cells.append(MD("## 10. Summary & Trading Insights"))

cells.append(CD("""\
# Realized vol vs. implied vol: are options rich or cheap?
print('=== Realized Vol vs. Implied Vol by Day ===')
for day in DAYS:
    rets = S[S['day'] == day]['log_ret'].dropna()
    rv   = rets.std() * np.sqrt(TICKS_PER_DAY * 252)
    atm_iv = iv_df[
        (iv_df['day'] == day) & (iv_df['strike'].between(5000, 5500))
    ]['iv'].median()
    print(f'  Day {day}: Realized vol={rv:.2%}  |  Median ATM IV={atm_iv:.2%}  |  Vol premium={(atm_iv-rv):.2%}')

print()
print('=== IV Skew (low strike vs. high strike IV) ===')
for day in DAYS:
    low_iv  = iv_df[(iv_df['day'] == day) & (iv_df['strike'] == 4500)]['iv'].median()
    atm_iv  = iv_df[(iv_df['day'] == day) & (iv_df['strike'] == 5200)]['iv'].median()
    high_iv = iv_df[(iv_df['day'] == day) & (iv_df['strike'] == 5500)]['iv'].median()
    print(f'  Day {day}: IV(4500)={low_iv:.2%}  IV(5200)={atm_iv:.2%}  IV(5500)={high_iv:.2%}  Skew(low-high)={(low_iv-high_iv):.2%}')

print()
print('=== Bid-Ask Spread as % of Mid (transaction cost) ===')
spread_pct = spread_df.copy()
spread_pct['spread_pct'] = spread_pct['spread'] / spread_pct['mid_price']
print(spread_pct.groupby('product')['spread_pct'].median().sort_values().map(lambda x: f'{x:.2%}').to_string())
"""))

cells.append(CD("""\
# Call-spread no-arb check: C(K1) - C(K2) <= K2 - K1
print('=== Call Spread No-Arb Check (C(K1) - C(K2) <= K2-K1) ===')
pairs = [(4000,4500),(4500,5000),(5000,5100),(5100,5200),
         (5200,5300),(5300,5400),(5400,5500),(5500,6000),(6000,6500)]
for day in DAYS:
    day_snap = raw[(raw['day'] == day) & (raw['timestamp'] > 900_000)]
    mids = day_snap.groupby('product')['mid_price'].median()
    violations = []
    for k1, k2 in pairs:
        c1 = mids.get(f'VEV_{k1}', np.nan)
        c2 = mids.get(f'VEV_{k2}', np.nan)
        if np.isnan(c1) or np.isnan(c2):
            continue
        if c1 - c2 > k2 - k1:
            violations.append(f'  K={k1}/{k2}: C_spread={c1-c2:.1f} > K_spread={k2-k1}  *** ARB ***')
    if violations:
        print(f'Day {day}: VIOLATIONS:')
        for v in violations: print(v)
    else:
        print(f'Day {day}: No call-spread arb violations.')
"""))

cells.append(CD("""\
# Model pricing table: fair prices using median IV per strike
model_iv = iv_df.groupby('strike')['iv'].median()
S_rep    = S['S'].median()
T_rep    = 4 / 252   # mid-round TTE (halfway through the 8-day window)

print(f'\\n=== Model Prices at S={S_rep:.0f}, TTE=4 days ({T_rep:.5f}yr) ===')
print(f'{"Strike":>8} {"IV (ann)":>10} {"Model price":>12} {"Intrinsic":>10} {"Time value":>10}')
for K, iv_med in model_iv.items():
    mp   = bs_call_price(S_rep, K, T_rep, R, iv_med)
    intr = max(S_rep - K, 0)
    tv   = mp - intr
    print(f'{K:>8} {iv_med:>10.1%} {mp:>12.2f} {intr:>10.2f} {tv:>10.2f}')
"""))

# ── Write notebook ─────────────────────────────────────────────────────────────
nb = nbformat.v4.new_notebook()
nb['cells'] = cells
nb['metadata'] = {
    'kernelspec': {
        'display_name': 'Python 3',
        'language': 'python',
        'name': 'python3',
    },
    'language_info': {
        'name': 'python',
        'version': '3.11.0',
    },
}

import os
out_path = os.path.join(os.path.dirname(__file__), 'options_analysis.ipynb')
nbformat.write(nb, out_path)
print(f'Written {len(cells)} cells to {out_path}')
