import os
import re
import sys

import Normalization.normalize as normal
from core.fragment import fragmentRegistry
from core.message import Message
from core.messageRepository import messageRepository
from core.trace import Trace
from detection.alternatives import normalize_node
from detection.permanent import build_sd, globaltraceslevels
from export.fsm import export_dot
from render.plantuml import PlantUMLRenderer
from render.printer import ASTPrinter
from render.resolver import Resolver


def print_registry():
    printer = ASTPrinter()
    for fid in sorted(fragmentRegistry.id_to_structure):
        print("=" * 60)
        print(f"Fragment {fid}")
        printer.visit(fragmentRegistry.get_structure(fid))


os.system('cls')


def parse_line(line):
    pattern = r"(C\d+)\[(O\d+)\]:(C\d+)\[(O\d+)\]\.(\w+)\(\)"
    match = re.match(pattern, line.strip())
    if not match:
        raise ValueError(f"Invalid line format: {line}")
    caller, caller_obj, callee, callee_obj, method = match.groups()
    return Message(caller, caller_obj, callee, callee_obj, method)


def load_trace(file_path):
    with open(file_path, "r") as f:
        return Trace([parse_line(line) for line in f if line.strip()])


def load_all_traces(folder_path):
    return [
        load_trace(os.path.join(folder_path, filename))
        for filename in os.listdir(folder_path)
        if filename.endswith(".txt")
    ]


def print_sd(node, indent=0):
    pad = "    " * indent
    if node.operator == "message":
        print(f"{pad}Message({node.value})")
        return
    print(f"{pad}{node.operator.upper()}")
    for child in node.operands:
        print_sd(child, indent + 1)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else "dataset/traces"

    traces = load_all_traces(folder)
    normaltraces = normal.normalize_traces(traces)
    for trace in normaltraces:
        messageRepository.register(trace)

    root = build_sd(normaltraces, 0, 0)

    resolver = Resolver(globaltraceslevels)
    print('len:', len(globaltraceslevels))
    expanded = resolver.expand(root, len(globaltraceslevels) - 1)
    print('expended:', expanded)

    sd = normalize_node(expanded)
    print('normalized: ', sd)
    text = PlantUMLRenderer().render(sd)

    print('root is', root)
    ASTPrinter().visit(root)
    print_registry()

    with open("diagram.puml", "w", encoding="utf-8") as f:
        f.write(text)
    print(text)

    fsm = export_dot(sd, "diagram.dot")
    print(fsm)
