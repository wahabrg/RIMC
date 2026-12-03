def merge_final_traces(traces):
    """
    Algorithm 4: Trace merging

    Input
        traces : final abstraction level
                 (list of CombinedTrace)

    Output
        bestOrderList : globally ordered CombinedMessages
    """

    max_len = max(len(tr) for tr in traces)

    bestOrderList = []

    # unresolved candidates carried from previous position
    concurrentGroup = []

    for currentPosition in range(max_len):

        # ----------------------------------------
        # Current position
        # ----------------------------------------

        currentGroup = []

        for tr in traces:

            if currentPosition < len(tr):

                cm = tr[currentPosition]

                # avoid duplicates
                if all(
                    x.identifier != cm.identifier
                    for x in currentGroup
                ):
                    currentGroup.append(cm)

        # ----------------------------------------
        # Previous unresolved +
        # Current position
        # ----------------------------------------

        for cm in currentGroup:

            if all(
                x.identifier != cm.identifier
                for x in concurrentGroup
            ):
                concurrentGroup.append(cm)

        # ----------------------------------------
        # Next position
        # ----------------------------------------

        nextGroup = []

        if currentPosition + 1 < max_len:

            for tr in traces:

                if currentPosition + 1 < len(tr):

                    cm = tr[currentPosition + 1]

                    if all(
                        x.identifier != cm.identifier
                        for x in nextGroup
                    ):
                        nextGroup.append(cm)

        # ----------------------------------------
        # Algorithm 4
        # ----------------------------------------

        while concurrentGroup:

            selected = None

            for fragment in concurrentGroup:

                appears_next = any(
                    fragment.identifier == nxt.identifier
                    for nxt in nextGroup
                )

                if not appears_next:

                    selected = fragment
                    break

            if selected is None:
                # all remaining fragments also
                # exist in next position
                break

            bestOrderList.append(selected)

            concurrentGroup.remove(selected)

    # ----------------------------------------
    # append remaining fragments
    # ----------------------------------------

    for fragment in concurrentGroup:

        if all(
            x.identifier != fragment.identifier
            for x in bestOrderList
        ):
            bestOrderList.append(fragment)

    return bestOrderList