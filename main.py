import os
import re
# import core
import Normalization.normalize as normal
# from core import messageRepository
from core.messageRepository import messageRepository
from core.message import Message
# from core.model import Node
from core.trace import Trace
from detection.alternatives import normalize_node
from detection.permanent import build_sd, prrint
from core.fragment import fragmentRegistry
from render.plantuml import PlantUMLRenderer
from export.fsm import export_dot
from render.printer import ASTPrinter
from render.resolver import Resolver
from detection.permanent import globaltraceslevels

def print_registry():

    printer = ASTPrinter()

    for fid in sorted(fragmentRegistry.id_to_structure):

        print("=" * 60)
        print(f"Fragment {fid}")

        printer.visit(
            fragmentRegistry.get_structure(fid)
        )

# from reconstruction.abstract import lift_to_combined_traces # iterative_permanent_detection
os.system('cls')

def parse_line(line):
    pattern = r"(C\d+)\[(O\d+)\]:(C\d+)\[(O\d+)\]\.(\w+)\(\)"
    match = re.match(pattern, line.strip())

    if not match:
        raise ValueError(f"Invalid line format: {line}")

    caller, caller_obj, callee, callee_obj, method = match.groups()

    return Message(caller, caller_obj, callee, callee_obj, method)

def load_trace(file_path):
    messages = []

    with open(file_path, "r") as f:
        for line in f:
            if line.strip():  # skip empty lines
                msg = parse_line(line)
                messages.append(msg)

    return Trace(messages)

def load_all_traces(folder_path):
    traces = []

    for filename in os.listdir(folder_path):
        if filename.endswith(".txt"):
            path = os.path.join(folder_path, filename)
            trace = load_trace(path)
            traces.append(trace)

    return traces

# def normalize_node(Node):
#     if not Node.children:
#         return None  # ❌ remove empty nodes

#     # normalize children first
#     new_children = []
#     for child in Node.children:
#         norm = normalize_node(child)
#         if norm is not None:
#             new_children.append(norm)

#     Node.children = new_children

#     # 🔥 remove empty again after cleaning
#     if not Node.children:
#         return None

#     # 🔥 flatten strict(strict(...))
#     if Node.type == 'strict':
#         flat_children = []

#         for child in Node.children:
#             if child.type == 'strict':
#                 flat_children.extend(child.children)  # 🔥 flatten
#             else:
#                 flat_children.append(child)

#         Node.children = flat_children

#     # 🔥 remove useless strict wrapper
#     if Node.type == 'strict' and len(Node.children) == 1:
#         return Node.children[0]

#     return Node    

def print_sd(node, indent=0):
    pad = "    " * indent

    if node.operator == "message":
        print(f"{pad}Message({node.value})")
        return

    print(f"{pad}{node.operator.upper()}")

    for child in node.operands:
        print_sd(child, indent + 1)

if __name__ == "__main__":
    import sys
    folder = sys.argv[1] if len(sys.argv) > 1 else "dataset/traces"

    traces = load_all_traces(folder)

    # for i, trace in enumerate(traces):
    #     print(f"\n--- Trace {i+1} ---")
    #     # print(trace)
    normaltraces = normal.normalize_traces(traces)
    for trace in normaltraces:
        messageRepository.register(trace)
    # globaltraceslevels.append(normaltraces)
    # sd = Node('strict')
    root = build_sd(normaltraces,0, 0)
    
    # for lev in globaltraceslevels:
    #     for tr in lev:
    #         for ms in tr:
    #             print ('.........',ms)
    
    resolver = Resolver(globaltraceslevels)
    print ('len:',len(globaltraceslevels))

    expanded = resolver.expand(root, len(globaltraceslevels)-1)
    

    renderer = PlantUMLRenderer()
    print ('expended:',expanded)
    sd = normalize_node(expanded)
    print ('normalized: ', sd)
    text = renderer.render(sd)
    # resolver = Resolver()
    # expanded = resolver.expand(root)
    
    print ('root is',root)
    # Debug
    from render.printer import ASTPrinter
    ASTPrinter().visit(root)

    # Registry
    print_registry()

    # PlantUML
    # from render.plantuml import PlantUMLRenderer

    # renderer = PlantUMLRenderer(resolver)

    # text = renderer.render(root)

    with open("diagram.puml", "w", encoding="utf-8") as f:
        f.write(text)

    print(text)

    fsm = export_dot(sd, "diagram.dot")
    print(fsm)






