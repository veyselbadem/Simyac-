import argparse

def main(argv=None):
    parser = argparse.ArgumentParser(prog="simyaci", description="Simyaci Yerel Asistan")
    parser.add_argument("prompt", nargs="?", help="Tek seferlik istem")
    parser.add_argument("--web", action="store_true", help="Web arayuzunu baslat")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8090)
    args = parser.parse_args(argv)

    if args.web:
        import uvicorn
        uvicorn.run("simyaci.web.server:app", host=args.host, port=args.port, reload=False)
        return 0

    if args.prompt:
        print(f"[Simyaci] {args.prompt}")
        return 0

    parser.print_help()
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
