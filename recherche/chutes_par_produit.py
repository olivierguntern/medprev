import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1] / 'src'))
import numpy as np, pandas as pd, modele6 as m6, modele7 as m7
p,tous,c2c,v=m6.charger_produits()
O,N=m7.matrices_page(p)
mv=pd.period_range("2018-07",v["mois"].max(),freq="M")
w=v.groupby(["cis","mois"])["boites"].sum().unstack(); w.columns=pd.PeriodIndex(w.columns,freq="M")
B=w.reindex(index=p["cis"],columns=mv).to_numpy(float); B=np.where(np.isnan(B),0,np.clip(B,0,None))
Tm=len(mv)
fam=p["atc"].str[:4].where(p["atc"].str.len()>=4,"?"+p["cis"])
G=m6.par_groupe(B.astype(np.float32),fam).astype(float)
# niveau habituel : médiane des 12 mois t-13..t-2, corrigée de la saison par la famille
ref=np.full_like(B,np.nan); rg=ref.copy()
for t in range(14,Tm):
    ref[:,t]=np.median(B[:,t-13:t-1],1); rg[:,t]=np.median(G[:,t-13:t-1],1)
sais=np.clip(G/np.maximum(rg,1),.6,1.6)
R=B/np.maximum(ref*sais,1)
mol=m6.par_groupe(B.astype(np.float32),p["cle"]).astype(float)-B
rm=np.full_like(B,np.nan)
for t in range(14,Tm): rm[:,t]=np.median(mol[:,t-13:t-1],1)
autres=(mol-rm*sais)/np.maximum(ref*sais,1)   # hausse des équivalents, en part du niveau du médicament
vend=ref>=1000
dec=(mv[0]-m7.MP[0]).n
Op=np.full_like(B,np.nan)
for t in range(Tm):
    if 0<=t+dec<O.shape[1]: Op[:,t]=O[:,t+dec]
ok=vend&~np.isnan(Op)
print("médicaments x mois suivis",ok.sum(),"sur la page",np.nansum(Op[ok]),f"{np.nanmean(Op[ok]):.2%}")
proche=np.zeros_like(B,bool)
for k in range(-3,4):
    proche|=np.nan_to_num(np.roll(Op,k,1))>0
for lo,hi in ((0,.1),(.1,.25),(.25,.5),(.5,.7),(.7,.9),(.9,1.1),(1.1,9)):
    m=ok&(R>=lo)&(R<hi)
    print(f"ventes {lo:.2f}-{hi:.2f} du niveau habituel : {m.sum():6d} cas, sur la page à ±3 mois {proche[m].mean():.1%}")
import modele3 as m3
print("\n=== chutes durables")
bas=(R<.5)
for d_ in (1,2,3):
    b=bas.copy()
    for k in range(1,d_): b[:,k:]&=bas[:,:-k]
    b&=ok
    i,t=np.where(b&(np.arange(Tm)<Tm-6))
    enc=R[i,t+6]<.5
    pg=Op[i,t]>0
    # arrêt définitif : ventes presque nulles ensuite
    print(d_,"mois de suite bas:",len(i),"encore bas 6 mois après",round(enc.mean(),2),"; presque zéro 6 mois après",round((R[i,t+6]<.05).mean(),2),"; sur la page",round(pg.mean(),2))
t=Tm-1
b=ok[:,t]&bas[:,t]&bas[:,t-1]&bas[:,t-2]&(Op[:,t]==0)
print("juin 2026 : bas depuis 3 mois et non déclaré :",b.sum())
print((p.loc[b,['nom']].assign(r=R[b,t].round(2),av=ref[b,t].astype(int),zero=R[b,t]<.05)).head(25).to_string())
print("\n=== Italie -> France, molécules avec peu de médicaments")
dern=int(np.where(~np.isnan(O).all(0))[0].max())
i7,_=m3.variables_italie(list(m7.MP[:dern+1]))
g=p[p.atc.str.len()==7].groupby('atc').indices
rows=[]
a0=(pd.Period('2022-02','M')-m7.MP[0]).n
for a,ix in g.items():
    for t in range(a0,dern-2):
        if np.nanmax(O[ix,t])>0: continue
        rows.append((a,len(ix),t,float(np.nanmax(N[ix,t+1:t+4])>0)))
q=pd.DataFrame(rows,columns=['atc','n','t','y']); q['mois']=m7.MP[q.t]
q=q.join(i7[['it_atc_ouvertes']],on=['atc','mois']); q['it']=q.it_atc_ouvertes.fillna(0)>0
for nm,c in (('1 à 5 médicaments',q.n<=5),('plus de 5',q.n>5)):
    z=q[c]; print(nm, z.groupby('it').y.agg(['size','mean']).round(4).to_dict('index'))
