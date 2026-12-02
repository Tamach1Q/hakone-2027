"""Reproduce the conditional (actual runner/leg known) baseline evaluation."""
import argparse
from pathlib import Path
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge
from collect import OUT, RAW, reference_team

FEATURES = ["10000", "half", "grade"]

def training_data(root):
    results = pd.read_csv(root / "race_results.csv")
    entries = pd.read_csv(root / "entries.csv")
    pbs = pd.read_csv(root / "personal_bests.csv")
    results = results[(results.race == "hakone") & (results.year < 2027)]
    results = results[~results.team.map(reference_team)]
    results = results[(results.status == "finished") & results.time_sec.notna()]
    # Conflicting section results are quarantined, not selected arbitrarily.
    results = results[~results.duplicated(["year","team","section"],keep=False)]
    pb = pbs.pivot(index=["year","athlete_id"],columns="event",values="time_sec").reset_index()
    data = results.merge(entries[["year","athlete_id"]],on=["year","athlete_id"],validate="many_to_one")
    data = data.merge(pb,on=["year","athlete_id"],how="left",validate="many_to_one")
    return data[data[["10000","half"]].notna().any(axis=1)].copy()

def model():
    return make_pipeline(SimpleImputer(strategy="median",add_indicator=True),
                         StandardScaler(),Ridge(alpha=10))

def validate(data):
    predictions = []
    for year in range(2022,2027):
        for section in range(1,11):
            train=data[(data.year<year)&(data.section==section)]
            test=data[(data.year==year)&(data.section==section)].copy()
            fitted=model().fit(train[FEATURES],train.time_sec)
            test["baseline_sec"]=train.time_sec.mean()
            test["predicted_sec"]=fitted.predict(test[FEATURES])
            predictions.append(test)
    out=pd.concat(predictions,ignore_index=True)
    out["baseline_abs_error"]=(out.time_sec-out.baseline_sec).abs()
    out["ridge_abs_error"]=(out.time_sec-out.predicted_sec).abs()
    out["residual_sec"]=out.time_sec-out.predicted_sec
    return out

def candidates(data,path):
    df=pd.read_csv(path).rename(columns={"pb_10000_sec":"10000","pb_half_sec":"half"})
    valid=df[["10000","half"]].notna().any(axis=1)
    parts=[]
    for section in range(1,11):
        fit=data[data.section==section]
        fitted=model().fit(fit[FEATURES],fit.time_sec)
        x=df[["team","name","grade","preferred_section"]].copy()
        x["section"]=section
        x["predicted_sec"]=float("nan")
        x.loc[valid,"predicted_sec"]=fitted.predict(df.loc[valid,FEATURES])
        x["status"]=valid.map({True:"predicted",False:"missing_both_pbs"})
        parts.append(x)
    return pd.concat(parts,ignore_index=True)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--processed",type=Path,default=OUT)
    p.add_argument("--profiles",type=Path,default=RAW/"profiles"/"2027.csv")
    args=p.parse_args()
    data=training_data(args.processed)
    print("training rows:",len(data))
    out=validate(data)
    cols=["baseline_abs_error","ridge_abs_error"]
    print("By year (MAE seconds):")
    print(out.groupby("year")[cols].mean().round(3))
    print("By section (MAE seconds):")
    print(out.groupby("section")[cols].mean().round(3))
    print("Overall:",out[cols].mean().round(3).to_dict())
    out.to_csv(args.processed/"baseline_validation.csv",index=False)
    if args.profiles.exists():
        pred=candidates(data,args.profiles)
        pred.to_csv(args.processed/"candidate_section_predictions.csv",index=False)
        print("Candidate-leg predictions:",pred.predicted_sec.notna().sum(),
              "of",len(pred))
    else:
        print("No candidate file; validation only.")
    print("Conditional validation only: actual historical runners and legs are known.")

if __name__=="__main__":
    main()
