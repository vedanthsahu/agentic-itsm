"""CLI: python -m demo_data {serve,write} (see demo_data/README.md)"""
import argparse

from demo_data.generator import generate, write_dataset


def serve(args):
    import uvicorn
    from demo_data.servicenow import create_app
    print(f"Demo ServiceNow on http://127.0.0.1:{args.port} (user demo, password demo)", flush=True)
    uvicorn.run(create_app(args.seed), host="127.0.0.1", port=args.port, ws="none", log_level="warning")


def write(args):
    data = generate(args.seed)
    write_dataset(data, args.out)
    print(f"{args.out}: {len(data.corpus)} documents, {len(data.queries)} questions, {len(data.answers)} answers")


parser = argparse.ArgumentParser(prog="python -m demo_data")
sub = parser.add_subparsers(required=True)
p = sub.add_parser("serve", help="run the ServiceNow stand-in on this computer")
p.add_argument("--port", type=int, default=8099)
p.set_defaults(fn=serve)
p = sub.add_parser("write", help="write a golden dataset for the evaluation package")
p.add_argument("--out", required=True)
p.set_defaults(fn=write)
for p in sub.choices.values():
    p.add_argument("--seed", type=int, default=1, help="another number gives other data")

if __name__ == "__main__":
    args = parser.parse_args()
    args.fn(args)
