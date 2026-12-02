import pandas as pd
import numpy as np

dfs = []
for day in ['-1', '0', '1']:
    p = pd.read_csv(f'data/ROUND_2/prices_ROUND_2_day_{day}.csv', sep=';')
    p = p[p['product'] == 'ASH_COATED_OSMIUM'].copy()
    
    for i in range(1, 4):
        p[f'bid_volume_{i}'] = p[f'bid_volume_{i}'].fillna(0)
        p[f'ask_volume_{i}'] = p[f'ask_volume_{i}'].fillna(0)
        
    p['bid_vol'] = p['bid_volume_1'] + p['bid_volume_2'] + p['bid_volume_3']
    p['ask_vol'] = p['ask_volume_1'] + p['ask_volume_2'] + p['ask_volume_3']
    p['obi'] = (p['bid_vol'] - p['ask_vol']) / (p['bid_vol'] + p['ask_vol'])
    
    p['mid'] = (p['bid_price_1'] + p['ask_price_1']) / 2.0
    p['mid_next_1'] = p['mid'].shift(-1)
    p['mid_next_5'] = p['mid'].shift(-5)
    p['mid_next_10'] = p['mid'].shift(-10)
    
    p['d_mid_1'] = p['mid_next_1'] - p['mid']
    p['d_mid_5'] = p['mid_next_5'] - p['mid']
    p['d_mid_10'] = p['mid_next_10'] - p['mid']
    
    dfs.append(p)

df = pd.concat(dfs, ignore_index=True)

print("Correlation with next tick mid change:")
print(df[['obi', 'd_mid_1', 'd_mid_5', 'd_mid_10']].corr()['obi'])

# What about extreme OBI?
print("\nExpected mid change 1 tick ahead based on OBI:")
bins = [-1.0, -0.8, -0.6, -0.2, 0.2, 0.6, 0.8, 1.0]
df['obi_bucket'] = pd.cut(df['obi'], bins=bins)
print(df.groupby('obi_bucket')['d_mid_1'].mean())

print("\nExpected mid change 5 ticks ahead based on OBI:")
print(df.groupby('obi_bucket')['d_mid_5'].mean())

