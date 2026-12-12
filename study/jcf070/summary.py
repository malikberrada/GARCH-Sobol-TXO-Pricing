"""Pair by scramble block. Keep reference uncertainty separate from the bootstrap."""
import csv
import json
import math
from pathlib import Path
import numpy as np

from plan import (P, B, HERE, TS, PAIR, FULL, METHODS, NAMES, KEYS, K, PLAN_HASH,
                  digest, require, slot, write_csv, write_json)
from history import historical, table, pct, unique

DETERMINISTIC = ("horizons.csv","targets.csv","fixed.csv","mechanism.csv","influence.csv")
VARIABLE = ("time.csv","throughput.csv")
ROWS = (len(NAMES),len(K))
INDEX = {"core":P["primary_steps"], **{str(t):[t] for t in TS}}


def arr(rows,key):
    a = np.array([[float(rows[key+(name,)][k]) for k in KEYS] for name in NAMES])
    require(a.shape==ROWS and np.isfinite(a).all(), "Valeurs invalides")
    return a


def references(raw,dest):
    rows = unique(raw/"ref_draws.csv",("method","steps","paths","seed","case"))
    n = str(P["ref_paths"])
    seeds = P["ref_seeds"]
    require(len(rows)==len(NAMES)*(len(TS)*sum(map(len,seeds.values()))+2),"Références incomplètes")
    targets = {"primary":{}, "ordinary":{}}
    records=[]
    for t in TS:
        draws = {m:np.stack([arr(rows,(m,str(t),n,str(s))) for s in z]) for m,z in seeds.items()}
        mu = {m:v.mean(0) for m,v in draws.items()}
        vs = {m:v.var(0,ddof=1)/len(v) for m,v in draws.items()}
        pooled = (mu[PAIR]+mu[FULL])/2
        pooled_se = np.sqrt(vs[PAIR]+vs[FULL])/2
        if t == 2:
            target = arr(rows,("gh128","2","0","0"))
            delta = np.abs(target-arr(rows,("gh96","2","0","0")))
            require(float(delta.max())<1e-5,"Contrôle de quadrature 96/128 à examiner")
        else:
            target = pooled
            delta = None
        targets["primary"][t] = target
        targets["ordinary"][t] = mu["sobol"]
        for i, label in enumerate(NAMES):
            for j,k in enumerate(K):
                records.append(dict(case=label,steps=t,k=k,primary=target[i,j],pooled=pooled[i,j],
                                    paired_mean=mu[PAIR][i,j],full_mean=mu[FULL][i,j],
                                    pooled_se=pooled_se[i,j],ordinary=mu["sobol"][i,j],
                                    ordinary_se=np.sqrt(vs["sobol"][i,j]),
                                    gh_abs_gap="" if delta is None else delta[i,j]))
    write_csv(dest/"targets.csv", records)
    return targets


def read_fixed(raw):
    rows = unique(raw/"prices.csv",("method","steps","paths","seed","case"))
    seeds = P["test_seeds"]
    require(len(rows)==len(NAMES)*len(TS)*len(METHODS)*len(P["paths"])*len(seeds),
            "Panel à budget fixe incomplet")
    return {n:{(m,t):np.stack([arr(rows,(m,str(t),str(n),str(s))) for s in seeds])
               for m in METHODS for t in TS} for n in P["paths"]}


def read_timed(raw,ms):
    rows = unique(raw/"time_prices.csv", ("method","steps","round","case"))
    logs = unique(raw/"time_log.csv",("method","steps","round"))
    require(len(logs)==len(METHODS)*len(TS)*B["rounds"] and len(rows)==len(logs)*len(NAMES),
            "Panel chronométré incomplet")
    values, counts = {}, []
    for i,t in enumerate(TS):
        for m in METHODS:
            v, u, elapsed, overs = [], [], [], []
            for r in range(B["rounds"]):
                tag = (m,str(t),str(r))
                z = logs[tag]
                used,end = float(z["used_ms"]),float(z["stopped_ms"])
                count = int(z["batches"])
                require(0 < used <= ms < end < math.inf and int(z["target_ms"])==ms,
                        "Délai invalide")
                require(1<=count<B["stride"] and int(z["first_seed"])==slot(t,r)
                        and int(z["paths"])==B["paths"]
                        and int(z["position"])==(METHODS.index(m)-i-r)%len(METHODS),
                        "Journal de temps incohérent")
                u.append(count)
                elapsed.append(used)
                overs.append(end-ms)
                v.append(arr(rows,tag))
            counts.append(dict(steps=t,method=m,target_ms=ms,min_batches=min(u),
                               median_batches=np.median(u),max_batches=max(u),
                               median_used_ms=np.median(elapsed),median_overrun_ms=np.median(overs),
                               min_used_ms=min(elapsed),max_used_ms=max(elapsed)))
            values[m,t] = np.stack(v)
    return values,counts


def bootstrap(a,b):
    """a and b are mean squared errors per paired replicate, never per strike."""
    require(a.shape==b.shape and a.ndim==1 and np.isfinite(a).all() and np.isfinite(b).all()
            and np.all(a>0) and np.all(b>=0), "Pertes appariées incorrectes")
    cfg = P["bootstrap"]
    ids = np.random.default_rng(cfg["seed"]).integers(len(a),size=(cfg["repeats"],len(a)))
    gains = 100*(1-np.sqrt(b[ids].mean(1)/a[ids].mean(1)))
    alpha = (1-cfg["level"])/2
    return np.quantile(gains,[alpha,1-alpha])


def compare_losses(vals,targets,budget):
    result=[]
    for label, by_t in targets.items():
        for scope, steps in INDEX.items():
            losses={}
            for m in METHODS:
                diff = np.stack([vals[m,t]-by_t[t] for t in steps],axis=1)
                losses[m] = (diff**2).mean(axis=(1,2,3))
            a,b = losses[PAIR], losses[FULL]
            lo,hi = bootstrap(a,b)
            rms = {m:float(np.sqrt(l.mean())) for m,l in losses.items()}
            result.append(dict(reference=label,budget=budget,steps=scope,
                        prices=len(steps)*len(NAMES)*len(K),replicates=len(a),
                        **{"rmse_"+m:y for m,y in rms.items()},
                        gain_pct=100*(1-rms[FULL]/rms[PAIR]),lo_pct=lo,hi_pct=hi,
                        gain_vs_sobol_pct=100*(1-rms[FULL]/rms["sobol"])))
    return result


def decompose(raw,v,primary):
    """All exact sample identities use divisor R. Average across prices last."""
    data = unique(raw/"halves.csv",("steps","paths","part","seed","case"))
    seeds=P["test_seeds"]
    require(len(data)==len(TS)*len(seeds)*len(NAMES)*3, "Demi-réseaux manquants")
    pieces={}
    for t in TS:
        for h in "XYR":
            pieces[t,h]=np.stack([arr(data,(str(t),"16384",h,str(s))) for s in seeds])
        for method,h in ((FULL,"Y"),(PAIR,"R")):
            require(np.max(abs((pieces[t,"X"]+pieces[t,h])/2-v[method,t]))<1e-6,
                    "Réassemblage des grilles incorrect")
    def cov(x,y):
        return np.mean((x-x.mean(0))*(y-y.mean(0)))
    def var(x):
        return cov(x,x)
    rows=[]
    for label,steps in INDEX.items():
        x,y,r=[np.stack([pieces[t,h] for t in steps],axis=1) for h in "XYR"]
        target=np.stack([primary[t] for t in steps])
        a,b=(x+r)/2,(x+y)/2
        variance_part=(var(r)-var(y))/4
        covariance_part=(cov(x,r)-cov(x,y))/2
        diff=var(a)-var(b)
        centering=np.mean((a.mean(0)-target)**2-(b.mean(0)-target)**2)
        delta=np.mean((a-target)**2-(b-target)**2)
        require(abs(variance_part+covariance_part-diff)<1e-9 and abs(delta-diff-centering)<1e-9,
                "Décomposition incorrecte")
        rows.append(dict(steps=label,var_x=var(x),var_y=var(y),var_r=var(r),cov_xy=cov(x,y),
                         cov_xr=cov(x,r),var_v06=var(a),var_v07=var(b),
                         marginal_part=variance_part,covariance_part=covariance_part,
                         variance_delta=diff,centering_delta=centering,mse_delta=delta))
    return rows


def select(rows,scope="core",ref="primary",budget=None):
    return next(r for r in rows if r["steps"]==scope and r["reference"]==ref
                and (budget is None or r["budget"]==budget))


def fmt(v,n=6):
    return f"{v:.{n}f}".replace(".",",")


def estimates(rows,budget):
    text=["| Séances | RMSE 0.6 | RMSE 0.7 | Gain | IC 95 % conditionnel | Gain, réf. Sobol |",
          "|---|---:|---:|---:|---:|---:|"]
    for scope in ["2","3","4","5","core","8"]:
        r = select(rows,scope,budget=budget)
        other = select(rows,scope,"ordinary",budget)
        label = {"core":"**2 à 5**","8":"8 (extension)"}.get(scope,scope)
        text.append(f"| {label} | {fmt(r['rmse_'+PAIR])} | {fmt(r['rmse_'+FULL])} | "
                    f"{pct(r['gain_pct'])} | [{pct(r['lo_pct'])} à {pct(r['hi_pct'])}] | "
                    f"{pct(other['gain_pct'])} |")
    return text


def influence(fixed):
    """Exploratory leave-one-horizon-out diagnostics for the primary grid."""
    values=[select(fixed,str(t),budget=16384) for t in P["primary_steps"]]
    a,b=[np.array([v["rmse_"+m]**2 for v in values]) for m in (PAIR,FULL)]
    delta=a-b
    result=[]
    for i,t in enumerate(P["primary_steps"]):
        old,new = [float(np.sqrt(np.delete(z,i).mean())) for z in (a,b)]
        result.append(dict(steps=t, mse_share_pct=100*delta[i]/delta.sum() if delta.sum()!=0 else "",
                           other_v06=old,other_v07=new,gain_other_pct=100*(1-new/old)))
    return result


def make_document(meta, old, fixed, mechanism, clock_rows, counts, sensitivity):
    primary=select(fixed,budget=16384)
    decision = ("La borne basse est positive." if primary["lo_pct"]>0 else
                "La borne basse ne permet pas de confirmer une réduction.")
    calc=mechanism[0]
    t5=sensitivity[-1]
    share = (fmt(t5["mse_share_pct"],2)+" %" if t5["mse_share_pct"]!="" else "une part indéterminée")
    summary = (f"Sur les 96 prix de deux à cinq séances, le réseau complet réduit la RMSE de "
               f"{pct(primary['gain_pct']).lstrip('+')} à 16 384 trajectoires. "
               "Les résultats varient selon l’échéance.")
    if clock_rows:
        measured=select(clock_rows)
        statement=("L’intervalle inclut zéro." if measured["lo_pct"]<=0<=measured["hi_pct"]
                   else "L’intervalle descriptif exclut zéro sur cette machine.")
        summary+=f" Au même budget de temps, le gain observé est de {pct(measured['gain_pct'])}. {statement}"
    lines=["# Better-GARCH 0.7.0 | Complément numérique","",
           f"Protocole {P['id']} sur {meta['device']}, Python {meta['python']}. "
           "Les erreurs portent sur l’intégration de prix synthétiques, en points d’indice. "
           "Le forward vaut 40 000.","",summary,"",table(old),
           "## Validation sur de nouveaux états","",
           "Les 96 prix principaux combinent quatre états, six strikes et quatre échéances. "
           "Les 24 prix à huit séances forment une extension distincte. "
           "Chaque brouillage porte sur tout le panneau. Les quatre méthodes partagent les mêmes graines de test.",
           "","### 16 384 trajectoires par prix","",*estimates(fixed,16384),"",
           f"Le gain principal atteint {pct(primary['gain_pct'])}. {decision} "
           "Ce critère s’applique uniquement au panneau et à la référence fixés. "
           "Les autres intervalles sont descriptifs.","",
           f"Dans ce diagnostic exploratoire, les prix à cinq séances représentent {share} de la "
           "baisse de l’erreur quadratique moyenne (MSE). En les retirant, la réduction de RMSE "
           f"atteint {pct(t5['gain_other_pct'])}. Le résultat agrégé ne décrit donc pas chaque échéance.","",
           "### 4 096 trajectoires par prix","",*estimates(fixed,4096),"",
           "La cible principale utilise une quadrature à deux séances et la moyenne de deux références "
           "stratifiées à plus long terme. La dernière colonne remplace la cible par une troisième référence, "
           "obtenue par Sobol ordinaire. Les intervalles utilisent 10 000 rééchantillonnages appariés "
           "des 24 brouillages. Ils laissent la référence et les états fixes.","",
           "## Origine de la différence de variance","",
           "Pour chaque prix, X désigne la première moitié partagée, Y la seconde moitié du réseau "
           "complet et R le reflet gaussien de X. Les variances et covariances se calculent entre "
           "brouillages, puis se moyennent sur les prix. Les écarts sont orientés 0.6 moins 0.7, en points carrés.","",
           "| Séances | Part marginale | Part des covariances | Écart de variance | Écart de centrage | Écart de MSE |",
           "|---|---:|---:|---:|---:|---:|"]
    for v in mechanism:
        name="2 à 5" if v["steps"]=="core" else v["steps"]
        nums=" | ".join(fmt(v[k],9) for k in ("marginal_part","covariance_part","variance_delta",
                                                "centering_delta","mse_delta"))
        lines.append(f"| {name} | {nums} |")
    lines+=["",f"Sur les échéances principales, la covariance moyenne de X avec R vaut "
            f"{fmt(calc['cov_xr'],8)} et celle de X avec Y vaut {fmt(calc['cov_xy'],8)}. "
            "L’écart de centrage mesure les écarts quadratiques des moyennes empiriques à la cible. "
            "Il ne permet pas de conclure à un biais de l’estimateur. La note méthodologique détaille les identités.",""]
    if clock_rows:
        ms=meta["time_ms"]
        mode="Budget prévu au protocole" if ms==B["milliseconds"] else "Budget exploratoire"
        lines += ["## Comparaison à temps égal","",
                 f"{mode} de {ms} ms par méthode, par échéance et par tour. "
                 "Chaque prix est la moyenne des estimations terminées avant la limite. "
                 "Un lot réunit les 24 prix d’une échéance et 4 096 trajectoires par prix. "
                 "Les IC descriptifs rééchantillonnent les 16 tours appariés.","",*estimates(clock_rows,ms),"",
                 "| Séances | Lots médians 0.6 | Lots médians 0.7 | Temps utile médian 0.6 (ms) | Temps utile médian 0.7 (ms) |",
                 "|---|---:|---:|---:|---:|"]
        for t in TS:
            a,b=[next(x for x in counts if x["steps"]==t and x["method"]==m) for m in (PAIR,FULL)]
            lines.append(f"| {t} | {fmt(a['median_batches'],1)} | {fmt(b['median_batches'],1)} | "
                         f"{fmt(a['median_used_ms'],2)} | {fmt(b['median_used_ms'],2)} |")
        lines+=["","Le temps utile est celui du dernier lot accepté. Le premier lot tardif est écarté. "
                "Les performances dépendent de la machine et de sa charge. Les lots utilisent des graines "
                "réservées à cette expérience. Les résultats à temps égal ne constituent pas un test de vitesse GPU/CPU.",""]
    lines+=["## Portée","",
            "Les scénarios supplémentaires sont synthétiques et ont été fixés localement avant le calcul. "
            "Le protocole ne dispose pas d’horodatage externe. Aucune donnée de marché future n’entre "
            "dans ces expériences. Le test de marché 2026 reste rétrospectif. La comparaison corrigée "
            "sur 3 377 puts donnait +0,0257 % avec un intervalle simultané de [−0,0387 %, +0,0900 %].",
            "",f"SHA-256 du protocole {PLAN_HASH}",""]
    return "\n".join(lines)


def analyse(raw,source,dest):
    meta=json.loads((raw/"run.json").read_bytes())
    require(meta["protocol"]==PLAN_HASH,"Protocole différent")
    for name in ("plan.py","experiment.py","test_engine.py"):
        require(digest(HERE/name)==meta["source_hashes"][name],"Code de mesure différent : "+name)
    needed=["ref_draws.csv","prices.csv","halves.csv"]
    if meta["time_ms"] is not None:
        needed += ["time_log.csv","time_prices.csv"]
    for name in needed:
        require(digest(raw/name)==meta["files"][name],"Fichier modifié : "+name)
    dest.mkdir(parents=True,exist_ok=False)
    old=historical(source,dest)
    targets=references(raw,dest)
    vals=read_fixed(raw)
    fixed = [row for n in P["paths"] for row in compare_losses(vals[n],targets,n)]
    parts=decompose(raw,vals[16384],targets["primary"])
    sensitivity=influence(fixed)
    write_csv(dest/"influence.csv",sensitivity)
    write_csv(dest/"fixed.csv",fixed)
    write_csv(dest/"mechanism.csv",parts)
    clock_rows,counts=[],[]
    info={"at_16384":select(fixed,budget=16384)}
    print("Gain 16384 |",pct(info["at_16384"]["gain_pct"]).replace("−","-"))
    if meta["time_ms"] is not None:
        vals,counts=read_timed(raw,meta["time_ms"])
        clock_rows=compare_losses(vals,targets,meta["time_ms"])
        write_csv(dest/"time.csv",clock_rows)
        write_csv(dest/"throughput.csv",counts)
        info["equal_time"]=select(clock_rows)
        print("Gain temps égal |",pct(info["equal_time"]["gain_pct"]).replace("−","-"))
    from figure import draw
    draw(dest/"figure.svg",fixed,clock_rows)
    write_json(dest/"key.json",info)
    report=make_document(meta,old,fixed,parts,clock_rows,counts,sensitivity)
    (dest/"resultats.md").write_text(report,encoding="utf-8",newline="\n")
    note=(HERE/"methode.md").read_text(encoding="utf-8")
    base=(HERE.parent/"docs"/"Better-GARCH-0.7.0-Rapport.md").read_text(encoding="utf-8")
    combined=base.rstrip()+"\n\n---\n\n"+report+"\n---\n\n"+note
    (dest/"rapport_complet.md").write_text(combined,encoding="utf-8",newline="\n")


def compare(tested,ref,include_time=False):
    def load(p):
        with p.open(encoding="utf-8-sig",newline="") as f:
            return list(csv.reader(f))
    names=DETERMINISTIC
    if include_time and (tested/"time.csv").exists():
        names+=VARIABLE
    for name in names:
        a,b=load(tested/name),load(ref/name)
        require(len(a)==len(b)>1 and a[0]==b[0],"Couverture différente : "+name)
        worst=0.
        for i,(x,y) in enumerate(zip(a[1:],b[1:],strict=True),2):
            require(len(x)==len(y)==len(a[0]),"Ligne incomplète")
            for key,l,r in zip(a[0],x,y,strict=True):
                if key in ("steps","group","method","paths","prices","case","reference","replicates",
                           "budget","observations","k") or not r:
                    require(l==r,f"{name} ligne {i} : {key}")
                else:
                    diff=abs(float(l)-float(r))
                    require(math.isfinite(diff) and diff<=1.e-6, f"{name} ligne {i} : {key}, écart {diff}")
                    worst=max(worst,diff)
        print("OK",name,"| max",format(worst,".5g"))
