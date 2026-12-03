from core.normalMessage import NormalMessage


def build_normal_trace(trace):
    normal_trace = []

    for i, msg in enumerate(trace.messages):
        nm = NormalMessage(
            order=i,
            sender_obj=msg.caller + msg.caller_obj,
            method=msg.method,
            receiver_obj=msg.callee + msg.callee_obj
        )
        normal_trace.append(nm)

    return normal_trace

def assign_identifiers(normal_traces):
    signature_to_id = {}
    current_id = 0

    for trace in normal_traces:
        for msg in trace:
            sig = msg.core_signature()

            if sig not in signature_to_id:
                signature_to_id[sig] = current_id
                current_id += 1

            msg.identifier = signature_to_id[sig]

    return signature_to_id

def normalize_traces(traces):
    # Step 1: build normal messages
    normal_traces = [build_normal_trace(tr) for tr in traces]

    # Step 2: assign identifiers across ALL traces
    assign_identifiers(normal_traces)

    return normal_traces