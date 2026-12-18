import math, os, subprocess, sys
from pathlib import Path

EPS = 1e-6 # max precision error
f1 = "out.txt"
f2 = "expected_out.txt"

def is_similar(a, b):
    is_int_a = is_int_b = True
    is_num_a = is_num_b = True
    ints = "1234567890"
    nums = "1234567890."

    for i in a:
        if i not in ints: is_int_a = False
        if i not in nums: is_num_a = False
    for i in b:
        if i not in ints: is_int_b = False
        if i not in nums: is_num_b = False
    
    if is_int_b: return a == b
    elif is_num_a and is_num_b:
        return math.isclose(float(a), float(b), abs_tol = EPS) or \
            math.isclose(float(a), float(b), rel_tol = EPS)
    else: return a == b

def is_similar_lis(a, b):
    if len(a) != len(b): return False
    for i in range(len(a)):
        if not is_similar(a[i], b[i]):
            return False
    return True

def blocks(text):
    result = [[]]
    for line in text.splitlines():
        if line.strip() == "-":
            result.append([])
        else:
            result[-1].extend(line.split())
    return result


def verdicts(output, expected, statuses=()):
    results = []
    actual = blocks(output)[1:-1]
    for i, wanted in enumerate(expected):
        if i < len(statuses) and statuses[i] != "OK":
            results.append(statuses[i])
        elif i < len(actual):
            if actual[i] in (["[RE]"], ["[TLE]"]):
                results.append(actual[i][0][1:-1])
            else:
                results.append("AC" if is_similar_lis(actual[i], wanted) else "WA")
        else:
            results.append("WA")
    if len(actual) > len(expected):
        results.extend(["WA"] * (len(actual) - len(expected)))
    return results


def report(results):
    for i, value in enumerate(results, 1):
        print(f"Testcase {i}: [{value}]")
    summary = ", ".join(f"[{value}] x {results.count(value)}"
                        for value in ("AC", "WA", "TLE", "RE")
                        if value in results)
    print("Final verdict")
    print(summary or "[WA] x 0")
    if verdict_file := os.environ.get("ECPP_RECORD_VERDICT"):
        Path(verdict_file).write_text(summary)
    if "TLE" in results:
        return 124
    if "RE" in results:
        return 2
    return 0 if results and all(v == "AC" for v in results) else 1


def run_case(data, limit, total_limit=None):
    env = dict(os.environ, ECPP_TIME_LIMIT=str(limit))
    try:
        options = dict(text=True, stdout=subprocess.PIPE, env=env,
                       timeout=(total_limit if total_limit is not None else limit) + 0.5)
        if isinstance(data, Path):
            with data.open(encoding="utf-8") as input_file:
                process = subprocess.run(["./a.out"], stdin=input_file, **options)
        else:
            process = subprocess.run(["./a.out"], input=data, **options)
        status = ("OK" if process.returncode == 0 else
                  "TLE" if process.returncode == 124 else "RE")
        return process.stdout, status
    except subprocess.TimeoutExpired as error:
        output = error.stdout or b""
        return output.decode(errors="replace"), "TLE"


def split_inputs(text):
    lines = text.splitlines()
    if not lines:
        return None
    try:
        count = int(lines[0])
    except ValueError:
        return None
    body = lines[1:]
    # Only infer single-line cases on recovery, when the counts match.
    if count == len(body):
        return ["1\n" + line + "\n" for line in body]
    return None


def run_all(limit, case_dir=None):
    text = Path("in.txt").read_text()
    expected = blocks(Path("expected_out.txt").read_text())[1:-1]
    separate = sorted(case_dir.glob("*.in"), key=lambda p: int(p.stem)) if case_dir else []
    if separate:
        expected = [case.with_suffix(".out").read_text().split() for case in separate]
    else:
        # Keep support for manually prepared in.txt and expected_out.txt.
        output, status = run_case(text, limit, limit * max(1, len(expected)))
        if status == "OK":
            Path("out.txt").write_text(output)
            return report(verdicts(output, expected))

        separate = split_inputs(text)
        if separate is None:
            lines = output.splitlines(keepends=True)
            boundary = max((i for i, line in enumerate(lines)
                            if line.strip() == "-"), default=-1)
            completed = "".join(lines[:boundary + 1]) or "-\n"
            Path("out.txt").write_text(completed + f"[{status}]\n-\n")
            actual = blocks(output)[1:-1]
            results = ["AC" if is_similar_lis(a, b) else "WA"
                       for a, b in zip(actual, expected)]
            results.append(status)
            if len(results) < len(expected):
                print("Cannot locate the remaining testcase input boundaries.", file=sys.stderr)
            return report(results)
    if separate is None or len(separate) != len(expected):
        print("Input and expected-output testcase counts differ.", file=sys.stderr)
        return 1
    results = []
    with open("out.txt", "w") as output_file:
        output_file.write("-\n")
        for i, (data, wanted) in enumerate(zip(separate, expected), 1):
            print(f"Running testcase {i}...", file=sys.stderr)
            output, status = run_case(data, limit)
            actual = blocks(output)[1:-1]
            if status == "OK" and len(actual) == 1:
                value = "AC" if is_similar_lis(actual[0], wanted) else "WA"
            else:
                value = status if status != "OK" else "WA"
            results.append(value)
            # The binary surrounds a successful case output with separators.
            if status != "OK":
                output_file.write(f"[{status}]\n")
            else:
                lines = output.splitlines()
                if lines and lines[0].strip() == "-":
                    lines.pop(0)
                if lines and lines[-1].strip() == "-":
                    lines.pop()
                if lines:
                    output_file.write("\n".join(lines) + "\n")
            output_file.write("-\n")
    return report(results)


if __name__ == "__main__":
    if len(sys.argv) in (3, 5) and sys.argv[1] == "--run":
        case_dir = Path(sys.argv[4]) if len(sys.argv) == 5 and sys.argv[3] == "--cases" else None
        raise SystemExit(run_all(float(sys.argv[2]), case_dir))
    output = Path(f1).read_text()
    if output.strip() == "[CE]":
        print("[CE]")
        raise SystemExit(1)
    expected = blocks(Path(f2).read_text())[1:-1]
    raise SystemExit(report(verdicts(output, expected)))
