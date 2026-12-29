"""C-1 of Blocked Check with its whole decision rule (21-blocked-check-final.md, section 6). Simulation only.

Printed per row: (English without rule, with rule, true gap), then the share of runs in which C-1 passes
(1) the sign-flip test, (2) also log-odds, (3) also both translations, (4) also the weak-strict English
difference, which is assumed to be 8 points in truth.
"""
import numpy as np, blocked_check_power as b
from concurrent.futures import ProcessPoolExecutor
def arm(p,reps,u,extra,lang):   # as b.rates, but returns two halves (translation A, B); shares the language effect
    sd=np.sqrt(b.SD_SHEET**2+b.SD_LANG**2+b.SD_SESSION**2+extra**2)
    x=b.centre(p,sd)+u+lang+(b.rng.normal(0,extra,40) if extra else 0)
    s=x[:,None]+b.rng.normal(0,b.SD_SESSION,(40,reps*2))
    return b.rng.random(s.shape)<b.inv(s)
lo=lambda k,n:np.log((k+.5)/(n-k+.5))
def one(base,ruled,gap):
    D=np.zeros(40);T=np.zeros((2,));G=[np.zeros(40) for _ in range(4)];N=[0]*4;odd=np.arange(40)%2
    ws=0
    for _ in range(2):
        u=b.rng.normal(0,b.SD_SHEET,40)
        L=lambda:b.rng.normal(0,b.SD_LANG,40)
        l=L();e0=arm(base,6,u,0,l);e1=arm(ruled,6,u,b.SD_RULE,l)
        o0=[];o1=[]
        for _ in range(4):
            l=L();o0.append(arm(base,3,u,0,l));o1.append(arm(ruled+gap,3,u,b.SD_RULE,l))
        o0=np.concatenate(o0,1);o1=np.concatenate(o1,1)
        D+=((e0.mean(1)-e1.mean(1))-(o0.mean(1)-o1.mean(1)))/2
        for i,a in enumerate((e0,e1,o0,o1)): G[i]+=a.sum(1);N[i]+=a.shape[1]
        l=L();ws+=(arm(ruled+.04,1,u,b.SD_RULE,l).mean()-arm(max(ruled-.04,.02),1,u,b.SD_RULE,l).mean())/2 # weak-strict truly 8 points apart
    p=b.flip(D)<.025
    # log-odds interval by resampling sheets, models pooled
    ix=b.rng.integers(0,40,(400,40))
    k=[g[ix].sum(1) for g in G]; n=[c*40 for c in N]
    z=(lo(k[0],n[0])-lo(k[1],n[1]))-(lo(k[2],n[2])-lo(k[3],n[3]))
    q=np.quantile(z,(.025,.975)); same=(q[0]>0 and D.mean()>0)or(q[1]<0 and D.mean()<0)
    both=np.sign(D[odd==0].mean())==np.sign(D[odd==1].mean())
    return p, p and same, p and same and both, p and same and both and abs(D.mean())>ws
def job(a):
    b.rng=np.random.default_rng(a[0]); return a[1:],np.round(np.mean([one(*a[1:]) for _ in range(300)],0),2).tolist()
if __name__=='__main__':
    A=[(b_,r,g) for b_,r in((.6,.25),(.4,.15),(.25,.10)) for g in(0,.1,.15)]
    with ProcessPoolExecutor(3) as pool:
        for x in pool.map(job,[(i,*a) for i,a in enumerate(A)]): print(x)
