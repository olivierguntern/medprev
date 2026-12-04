import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1] / 'src'))
import numpy as np, pandas as pd, modele6 as m6, modele7 as m7, re
p,tous,c2c,v=m6.charger_produits(); O,N=m7.matrices_page(p)
v=v.copy()
# tous les médicaments vendus, y compris ceux retirés depuis : sinon le passé du groupe est faux
mv=pd.period_range("2018-07",v["mois"].max(),freq="M"); Tm=len(mv)
w=v.groupby(["cis","mois"])["boites"].sum().unstack(); w.columns=pd.PeriodIndex(w.columns,freq="M")
import modele1 as m1
compo=m1.lire_bdpm("CIS_COMPO_bdpm.txt",["cis","element","code","substance","dosage","ref","nature","lien"])
sa=compo[compo.nature=="SA"].groupby("cis").substance.agg(lambda x:"|".join(sorted(set(x))))
t=tous.copy(); t["cle"]=t.cis.map(sa).fillna("").map(m6.cle_mol)
def forme(f,vo):
    f=m6.norme(f); 
    if re.search("inject|intravein|perfusion|sous cutan|intramus",m6.norme(vo)+" "+f): return "injectable"
    for k in ("collyre","pommade ophtalmique","comprime","gelule","capsule","suspension","solution","sirop","poudre","granule","creme","gel","pommade","suppositoire","dispositif","spray","emulsion"):
        if k in f: return {"gelule":"oral sec","capsule":"oral sec","comprime":"oral sec","sirop":"buvable","suspension":"buvable","solution":"buvable","granule":"buvable","poudre":"buvable"}.get(k,k)
    return f[:12]
t["g"]=t.cle.fillna("?"+t.cis)+" / "+[forme(a,b) for a,b in zip(t.forme,t.voie)]
g=dict(zip(t.cis,t.g))
W=w.reindex(columns=mv).fillna(0).clip(lower=0); W["g"]=W.index.map(g); W=W.dropna(subset=["g"]).groupby("g").sum()
B=W.to_numpy(float); gr=list(W.index); pos={k:i for i,k in enumerate(gr)}
p["g"]=p.cis.map(g); pi=p["g"].map(pos)
dec=(mv[0]-m7.MP[0]).n; OG=np.full(B.shape,np.nan)
OO=np.nan_to_num(O); val=~np.isnan(O).all(0)
for a,ix in p.dropna(subset=["g"]).groupby("g").indices.items():
    if a in pos:
        for q in range(Tm):
            if 0<=q+dec<O.shape[1] and val[q+dec]: OG[pos[a],q]=OO[ix,q+dec].max()
encore=np.array([a in set(p.g) for a in gr])
def r3(q): return B[:,q-2:q+1].sum(1)
res=[]
for q in range(20,Tm):
    ref=np.median(np.stack([B[:,q-14+k:q-11+k].sum(1) for k in range(0,10)]),0)   # 3 mois glissants, l'année d'avant
    an=r3(q-12)
    r=np.minimum(9,r3(q)/np.maximum(ref,1)); ra=np.minimum(9,r3(q)/np.maximum(an,1))
    res.append((ref,r,ra))
ref=np.array([x[0] for x in res]).T; R=np.array([x[1] for x in res]).T; RA=np.array([x[2] for x in res]).T
off=20
if __name__=="__main__":
    print("groupes",len(gr))
    for seuil in (.3,.5,.6):
        c=(ref>=1500)&(np.maximum(R,RA)<seuil)&~np.isnan(OG[:,off:])
        i,q=np.where(c); q_=q+off
        m=q_<Tm-6; i2,q2=i[m],q[m]
        ap=np.array([np.nanmax(OG[a,max(0,b-3):b+13])>0 for a,b in zip(i2,q2+off)])
        enc=np.array([R[a,b+6]<.6 for a,b in zip(i2,q2)]); 
        base=(ref>=1500)&~np.isnan(OG[:,off:])
        bi,bq=np.where(base); k=np.random.default_rng(0).choice(len(bi),4000); 
        bap=np.mean([np.nanmax(OG[a,max(0,b-3):b+13])>0 for a,b in zip(bi[k],bq[k]+off)])
        rem=np.array([R[a,b:b+13].max()>.8 for a,b in zip(i2,q2)])
        print(f"seuil {seuil}: {len(i)} cas, {len(set(i))} groupes ; sur la liste ANSM (-3 à +12 mois) {ap.mean():.0%} contre {bap:.0%} ; encore bas 6 mois après {enc.mean():.0%} ; remonté dans l'année {rem.mean():.0%}")
    q=Tm-1-off
    c=(ref[:,q]>=1500)&(np.maximum(R[:,q],RA[:,q])<.5)&encore
    print("juin 2026 :",c.sum(),"dont sur la liste ANSM",int(np.nansum(OG[c,Tm-1])))
    for a in np.where(c)[0]:
        print(f"{gr[a][:60]:60} {ref[a,q]/3:8.0f}/mois -> {B[a,-3:].mean():8.0f} {'ANSM' if OG[a,Tm-1]>0 else ''}")
