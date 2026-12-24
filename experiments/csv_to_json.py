import pandas as pd
import json

df = pd.read_csv(
    r"qa_pairs.csv",
    encoding="utf-8"
)

records = df.to_dict(orient="records")

with open("Training_data.json","w",encoding="utf-8") as f:
    json.dump(records,f,indent=4)
