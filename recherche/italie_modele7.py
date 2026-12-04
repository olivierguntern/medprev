import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1] / 'src'))
import numpy as np, pandas as pd, modele6 as m6, modele7 as m7, modele3 as m3
p,tous,c2c,v=m6.charger_produits(); M=m6.matrice_signalements(p,tous,c2c); O,N=m7.matrices_page(p)
cles=p['cle'].to_numpy(); dern=int(np.where(~np.isnan(O).all(0))[0].max())
L=max(11,dern-(m6.T-1)); S=max(5,dern-(pd.Period(v['mois'].max(),'M')-m7.MP[0]).n)
x,xp=m6.construire(p,M,v,12,L-S),m7.variables_page(p,O,N)
i7,i5=m3.variables_italie(list(m7.MP[:dern+1]))
d2=dern-3; d1=d2-11
# la liste italienne commence en 10/2021 : les « nouveautés » ne valent qu'à partir de 2022
A0=(pd.Period('2022-02','M')-m7.MP[0]).n
def tab(a,b):
    i,t,X=m7.tableau(p,x,xp,O,a,b,L); y=m7.cible_page(N,i,t)
    k=pd.DataFrame({'atc':p['atc'].to_numpy()[i],'mois':m7.MP[t]}); k['atc5']=k.atc.str[:5]
    k=k.join(i7,on=['atc','mois']).join(i5,on=['atc5','mois'])[m3.VAR_IT].fillna(0)
    return i,t,pd.concat([X.reset_index(drop=True),k],axis=1),y
i,t,X,y=tab(A0,d1-3); i2,t2,X2,y2=tab(d1,d2)
for c in ('it_atc_nouv_3','it_atc_ouvertes'):
    a=X2[c]>0; print(c,'avec',round(y2[a].mean(),4),'sans',round(y2[~a].mean(),4),'part',round(a.mean(),2))
res={}
for nom,vv in (('sans Italie',m7.TOUT),('avec Italie',m7.TOUT+m3.VAR_IT)):
    s=m6.apprendre(X[vv],y).predict_proba(X2[vv])[:,1]; res[nom]=m7.mesurer(s,y2,t2,cles[i2])
print(pd.DataFrame(res).T.round(4).to_string())
