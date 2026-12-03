
import copy

from core.model import Node
from reconstruction.matcher import accepts

def remove_recurring_operands(operands):

    unique = []

    for op in operands:
        if op not in unique:
            unique.append(op)
    return unique

# def longest_common_suffix(seqs):

#     if not seqs:
#         return []

#     suffix = list(seqs[0])

#     for seq in seqs[1:]:

#         k = 0

#         while (
#             k < len(suffix)
#             and k < len(seq)
#             and suffix[-1-k] == seq[-1-k]
#         ):
#             k += 1

#         suffix = suffix[len(suffix)-k:]

#     return suffix

# def longest_common_prefix(seqs):

#     if not seqs:
#         return []

#     prefix = list(seqs[0])

#     for seq in seqs[1:]:

#         k = 0

#         while (
#             k < len(prefix)
#             and k < len(seq)
#             and prefix[k] == seq[k]
#         ):
#             k += 1

#         prefix = prefix[:k]

#     return prefix

# def remove_opt_subseqs(operands):

#     long_ops = [op for op in operands if len(op) > 1]

#     if len(long_ops) < 2:
#         return operands, None

#     prefix = longest_common_prefix(long_ops)

#     if len(prefix) < 2:
#         return operands, None

#     # ---------- key condition ----------
#     has_extended = False
#     has_missing = False

#     for op in operands:

#         if op[:len(prefix)] == prefix:

#             if len(op) > len(prefix):
#                 has_extended = True

#         else:
#             has_missing = True

#     if not (has_extended and has_missing):
#         return operands, None

#     # -----------------------------------

#     new_ops = []

#     for op in operands:

#         if op[:len(prefix)] == prefix:
#             new_ops.append(op[len(prefix):])

#         else:
#             new_ops.append(op)

#     return new_ops, prefix

def longest_common_prefix(seqs):

    if not seqs:
        return []

    prefix = list(seqs[0])

    for seq in seqs[1:]:

        k = 0

        while (
            k < len(prefix)
            and k < len(seq)
            and prefix[k] == seq[k]
        ):
            k += 1

        prefix = prefix[:k]

    return prefix


def longest_common_suffix(seqs):

    if not seqs:
        return []

    suffix = list(seqs[0])
    print ('suffix list:', suffix)
    for seq in seqs[1:]:

        k = 0

        while (
            k < len(suffix)
            and k < len(seq)
            and suffix[-1-k] == seq[-1-k]
        ):
            k += 1

        if k == 0:
            suffix = []
        else:
            suffix = suffix[-k:]

    return suffix

def ends_with(seq, suffix):
    if len(suffix) > len(seq):
        return False
    return seq[-len(suffix):] == suffix


def candidate_suffixes(operands):
    """
    Return all non-empty suffixes appearing in at least two operands.
    Longest suffixes come first.
    """

    counts = {}

    for op in operands:

        for i in range(1, len(op) + 1):

            s = tuple(op[-i:])
            counts[s] = counts.get(s, 0) + 1

    candidates = [
        list(s)
        for s, c in counts.items()
        if c >= 2
    ]

    candidates.sort(key=len, reverse=True)

    return candidates

def remove_optional_suffix(operands):

    candidates = candidate_suffixes(operands)

    operand_set = {tuple(op) for op in operands}

    for suffix in candidates:

        suffixed = []
        reduced_operands = []

        for op in operands:

            if ends_with(op, suffix):

                suffixed.append(op)

                reduced = op[:-len(suffix)]

                reduced_operands.append(tuple(reduced))

        if len(suffixed) < 2:
            continue

        # Every reduced operand must already exist
        if not all(r in operand_set for r in reduced_operands):
            continue

        # Every standalone reduced operand must correspond
        standalone = {
            tuple(op)
            for op in operands
            if tuple(op) in reduced_operands
        }

        if standalone != set(reduced_operands):
            continue

        # Perform replacement
        new_operands = []

        for op in operands:

            if ends_with(op, suffix):

                new_operands.append(op[:-len(suffix)])

            else:

                new_operands.append(op)

        return new_operands, suffix

    return operands, None

# def remove_optional_suffix(operands):

#     candidates = candidate_suffixes(operands)

#     operand_set = {tuple(op) for op in operands}

#     for suffix in candidates:

#         reduced = []
#         changed = False

#         for op in operands:

#             if ends_with(op, suffix):

#                 changed = True
#                 reduced.append(op[:-len(suffix)])

#             else:

#                 reduced.append(op)

#         if not changed:
#             continue

#         # every shortened operand must already exist
#         ok = True

#         for old, new in zip(operands, reduced):

#             if old != new:

#                 if tuple(new) not in operand_set:

#                     ok = False
#                     break

#         if ok:

#             return reduced, suffix

#     return operands, None

# def remove_opt_subseqs(operands):

#     # ---------- PREFIX ----------

#     long_ops = [op for op in operands if len(op) > 1]

#     if len(long_ops) >= 2:

#         prefix = longest_common_prefix(long_ops)
#         print ('prefix: ',prefix)
#         if len(prefix) >= 1:

#             has_extended = False
#             has_missing = False

#             for op in operands:

#                 if op[:len(prefix)] == prefix:

#                     if len(op) > len(prefix):
#                         has_extended = True

#                 else:
#                     has_missing = True

#             if has_extended and has_missing:

#                 new_ops = []

#                 for op in operands:

#                     if op[:len(prefix)] == prefix:
#                         new_ops.append(op[len(prefix):])
#                     else:
#                         new_ops.append(op)

#                 return new_ops, ("prefix", prefix)

#     # ---------- SUFFIX ----------

#     long_ops = [op for op in operands if len(op) > 1]

#     if len(long_ops) >= 2:

#         suffix = longest_common_suffix(long_ops)
#         print ('suffix: ',suffix)
#         if len(suffix) >= 1:

#             has_extended = False
#             has_missing = False

#             for op in operands:

#                 if op[-len(suffix):] == suffix:

#                     if len(op) > len(suffix):
#                         has_extended = True

#                 else:
#                     has_missing = True

#             if has_extended and has_missing:

#                 new_ops = []

#                 for op in operands:

#                     if op[-len(suffix):] == suffix:
#                         new_ops.append(op[:-len(suffix)])
#                     else:
#                         new_ops.append(op)

#                 return new_ops, ("suffix", suffix)

#     return operands, None

def starts_with(seq, prefix):

    if len(prefix) > len(seq):
        return False

    return seq[:len(prefix)] == prefix


def candidate_prefixes(operands):
    """
    Return all non-empty prefixes appearing in at least two operands.
    Longest prefixes first.
    """

    counts = {}

    for op in operands:

        for i in range(1, len(op) + 1):

            p = tuple(op[:i])
            counts[p] = counts.get(p, 0) + 1

    candidates = [
        list(p)
        for p, c in counts.items()
        if c >= 2
    ]

    candidates.sort(key=len, reverse=True)

    return candidates

def remove_optional_prefix(operands):

    candidates = candidate_prefixes(operands)

    operand_set = {tuple(op) for op in operands}

    for prefix in candidates:

        reduced_pairs = []
        reduced_operands = []

        # operands beginning with prefix
        prefixed = []

        for op in operands:

            if starts_with(op, prefix):

                prefixed.append(op)

                reduced = op[len(prefix):]

                reduced_pairs.append((tuple(op), tuple(reduced)))

                reduced_operands.append(tuple(reduced))

        if len(prefixed) < 2:
            continue

        # every reduced operand must already exist
        if not all(r in operand_set for r in reduced_operands):
            continue

        # every standalone reduced operand must come from removing prefix
        standalone = {
            tuple(op)
            for op in operands
            if tuple(op) in reduced_operands
        }

        if standalone != set(reduced_operands):
            continue

        # perform replacement
        new_operands = []

        for op in operands:

            if starts_with(op, prefix):

                new_operands.append(op[len(prefix):])

            else:

                new_operands.append(op)

        return new_operands, prefix

    return operands, None

# def remove_optional_prefix(operands):

#     candidates = candidate_prefixes(operands)

#     operand_set = {tuple(op) for op in operands}

#     for prefix in candidates:

#         reduced = []
#         changed = False

#         for op in operands:

#             if starts_with(op, prefix):

#                 changed = True
#                 reduced.append(op[len(prefix):])

#             else:

#                 reduced.append(op)

#         if not changed:
#             continue

#         # Every shortened operand must already exist
#         ok = True

#         for old, new in zip(operands, reduced):

#             if old != new:

#                 if tuple(new) not in operand_set:

#                     ok = False
#                     break

#         if ok:

#             return reduced, prefix

#     return operands, None

def remove_opt_subseqs(operands):
    extracted = []
    while True:

        # detect prefix
        new_prefix, prefix = remove_optional_prefix(operands)

        # detect suffix
        new_suffix, suffix = remove_optional_suffix(operands)

        if prefix is None and suffix is None:
            break

        if prefix is not None and suffix is None:
            operands = new_prefix
            extracted = prefix
            break

        if suffix is not None and prefix is None:
            operands = new_suffix
            extracted = suffix
            break

        # both exist

        if len(prefix) >= len(suffix):
            operands = new_prefix
            extracted = prefix
        else:
            operands = new_suffix
            extracted = suffix
    
        break    
    return operands, extracted

def left_stem(operands):

    freq = {}

    for op in operands:
        if op:
            freq[op[0]] = freq.get(op[0], 0) + 1

    if not freq:
        return None, 0

    stem, count = max(freq.items(), key=lambda x: x[1])

    if count >= 2:
        return stem, count
    else:
        return None, 0
    
    # return stem, count if count >= 2 else None, None

def right_stem(operands):

    freq = {}

    for op in operands:
        if op:
            freq[op[-1]] = freq.get(op[-1], 0) + 1

    if not freq:
        return None, 0

    stem, count = max(freq.items(), key=lambda x: x[1])
    
    if count >= 2:
        return stem, count
    else:
        return None, 0

    # return stem, count if count >= 2 else None, None

def operand_to_strict(op, current_level):
    return Node(
        "strict",
        operands=[
            Node("message", value=m)
            for m in op
        ]
    )

# def make_alt(operands, current_level):
#     """
#     Normalize an alternative before creating it.
#     """

#     operands = remove_recurring_operands(
#         [op for op in operands if op]
#     )

#     if len(operands) == 0:
#         return None

#     if len(operands) == 1:
#         return operand_to_strict(operands[0], current_level)

#     return Node(
#         "alt",
#         operands=[
#             operand_to_strict(op, current_level)
#             for op in operands
#         ]
#     )

def normalize_node(node):

    if node is None:
        return None

    node_type = node.operator

    # -----------------------------------
    # ALT
    # -----------------------------------
    if node_type == "alt":

        operands = []

        for op in node.operands:

            op = normalize_node(op)

            if op is None:
                continue

            operands.append(op)

        # remove duplicate operands
        unique = []
        for op in operands:
            if op not in unique:
                unique.append(op)

        operands = unique

        # no operand
        if len(operands) == 0:
            return None

        # only one operand -> not an alt
        if len(operands) == 1:
            only = operands[0]

            return only

            # return only

        node.operands = operands
        return node

    # -----------------------------------
    # STRICT
    # -----------------------------------
    if node_type == "strict":

        children = []

        for child in node.operands:

            child = normalize_node(child)

            if child is None:
                continue

            # flatten strict(strict(...))
            if child.operator == "strict":
                children.extend(child.operands)
            else:
                children.append(child)

        if len(children) == 0:
            return None

        if len(children) == 1:
            return children[0]

        node.operands = children
        return node

    # -----------------------------------
    # OPT
    # -----------------------------------
    if node_type == "opt":

        if not node.operands:
            return None

        operand = normalize_node(node.operands[0])

        if operand is None:
            return None

        # opt(opt(x)) -> opt(x)
        if operand.operator == "opt":
            return operand

        node.operands = [operand]
        return node
    
    return node

def extract_sublist(sublist, mainlist):
    """Remove first occurrence and return both the removed and remaining"""
    sub_len = len(sublist)
    # print('sublist:',sublist,' main l:',mainlist)
    for i in range(len(mainlist) - sub_len + 1):
        if mainlist[i:i+sub_len] == sublist:
            removed = mainlist[i:i+sub_len]
            remaining = mainlist[:i] #+ mainlist[i+sub_len:]
            return removed, remaining
    
    return None, mainlist

def recurse_stem(operands, current_level, all_operands):
    print (' ............................................ new recursion')
    has_orgEmpty = any(len(op) == 0 for op in operands)

    if has_orgEmpty:
        print ('haaaaaaaaaaaaaas emmmmmmmmmmmmpty')
        operands = [op for op in operands if op]
    
    # ---------------------------------------------
    # Step 1 : remove duplicate operands
    # ---------------------------------------------
    operands = remove_recurring_operands(operands)
    print ('delete duplicate get:', operands)
    if len(operands) == 0:
        print ('                no operand        !')
        return normalize_node(
                        Node(
                            "strict",
                            operands=[]
                        ))
    if len(operands) == 1:
        print ('Onnnnnnnnnnnnnnnnnnne Oppppppppppppppppppreand')

        fragment = operand_to_strict(operands[0], current_level)
        print ('frag: ', fragment)
        if has_orgEmpty:
            return normalize_node(
                Node(
                    "opt",
                    operands=[fragment]
                ))

        # return fragment
        return normalize_node(fragment)

    # ---------------------------------------------
    # Step 2 : extract optional subsequences
    # ---------------------------------------------
    # operands, opt_prefix = remove_opt_subseqs(operands)
    opt_prefix = None
    operands = remove_recurring_operands(operands)
    # print ('extract opt subseq: oper:',operands,' optprefix: ',opt_prefix)
    left_chain = []
    right_chain = []
    
    left, right = None, None
    left, countl = left_stem(operands)
    right, countr = right_stem(operands)
    keepOperands =[]
        # countl = countl if countl is not None else 0
        # countr = countr if countr is not None else 0
        
    if left is not None and (countl >= countr):
        print ('...................... left ...................')
        mainoperands = []
        
        mainoperands = copy.deepcopy(operands)
            
        for op in operands:
            if op and op[0] == left:
                op.pop(0)
                keepOperands.append(op)
            elif not op:
                keepOperands.append(op)
        # print('main oper after:',mainoperands)
        changed = True
        rest_operands = []
        rest_removed = []
        for op in keepOperands:
            rest_operands = []
            if op:
                for oper in mainoperands:
                    # print (' oper main:',oper)
                    removed, remained = extract_sublist(op, oper)
                    rest_operands.append(remained)
                    # print('loop rest op:',rest_operands)
                    rest_removed.append(removed)
                mainoperands = rest_operands
                
        # rest_operands = operands
        
        if countl == len (operands):
            left_chain.append(left)
            
            left_nodes = [
                Node("message", value=x)
                    for x in left_chain
                ]
            
            return Node(
                "strict",
                
                operands=left_nodes + [recurse_stem (operands, current_level,rest_operands)]
            )
        else:
            operands = remove_recurring_operands(operands)
            # operands, _ = remove_opt_subseqs(operands)
            print ('left operands: ',operands)
            # keepOperands.append(op)
            operands = remove_recurring_operands(keepOperands)
            print ('operands keep: ',operands)
            
            OPERANDS =[]
            has_empty = False
            for op in operands:
                if op != []:
                    OPERANDS.append(op)
                else:
                    has_empty =True
            print ('has empty: ', has_empty)
            # ---------------------------------------------
            # Step 4 : build remaining ALT
            # ---------------------------------------------
            if OPERANDS == []:
                return None
            
            if len(OPERANDS) == 1:

                result = operand_to_strict(OPERANDS[0], current_level)

            else:

                result = Node(
                    "alt",
                    operands=[
                        operand_to_strict(op, current_level)
                        for op in OPERANDS
                    ]
                )
                
                if has_empty:
        
                    result = Node(
                        "opt",
                        operands=[result]
                    )
                    
                # print ('rest op:', rest_operands)
                # print ('remov op:', rest_removed)
            return Node(
                            "strict",
                            
                            operands = [recurse_stem(rest_operands, current_level, all_operands)] + [result])
        # operands = remove_recurring_operands(operands)
    print('000000000:     ',operands,' left: ', left,' lcount:',countl, ' rightstem: ',right, 'rcount:',countr)
    if right is not None and countr > countl:
        print ('...................... right ...................')
        # if countr == len (operands):
        #     right_chain.insert(0, right)
        mainoperands = []
        
        mainoperands = copy.deepcopy(operands)
        

        for op in operands:
            if op and op[-1] == right:
                op.pop()
                keepOperands.append(op)
            elif not op:
                keepOperands.append(op)
        
        rest_operands = []
        rest_removed = []
        for op in keepOperands:
            rest_operands = []
            if op:
                for oper in mainoperands:
                    # print (' oper main:',oper)
                    removed, remained = extract_sublist(op, oper)
                    rest_operands.append(remained)
                    # print('loop rest op:',rest_operands)
                    rest_removed.append(removed)
                mainoperands = rest_operands
                  
        
        if countr == len (operands):
            right_chain.insert(0, right)
            
            # left_nodes = [
            #     Node("message", value=x)
            #         for x in left_chain
            #     ]
            # return Node(
            #     "strict",
                
            #     operands=left_nodes + recurse_stem (operands)
            # )
            right_nodes = [
                Node("message", value=x)
                for x in right_chain
            ]

            # if result.operator == "strict":
            #     children = result.operands
            # else:
            #     children = [result]

            result = Node(
                "strict",
                operands = [recurse_stem (mainoperands, current_level, rest_operands)] + right_nodes
            )
            print ('rigt result:', normalize_node(result))
        else:
            operands = remove_recurring_operands(operands)
            # operands, _ = remove_opt_subseqs(operands)
            print ('operands: ',operands)
            # keepOperands.append(op)
            operands = remove_recurring_operands(keepOperands)
            print ('operands keep: ',operands)
            OPERANDS =[]
            has_empty = False
            for op in operands:
                if op != []:
                    OPERANDS.append(op)
                else:
                    has_empty =True
            print ('has empty: ', has_empty)
            # ---------------------------------------------
            # Step 4 : build remaining ALT
            # ---------------------------------------------
            if OPERANDS == []:
                return None
            
            if len(OPERANDS) == 1:

                result = operand_to_strict(OPERANDS[0], current_level)

            else:

                result = Node(
                    "alt",
                    operands=[
                        operand_to_strict(op, current_level)
                        for op in OPERANDS
                    ]
                )
                
                if has_empty:
        
                    result = Node(
                        "opt",
                        operands=[result]
                    )
            return Node(
                            "strict",
                            
                            operands = [result] + [recurse_stem(operands, current_level, rest_operands)])
    OPERANDS =[]
    has_empty = False
    for op in operands:
        if op != []:
            OPERANDS.append(op)
        else:
            has_empty =True
    print ('has empty: ', has_empty)
    # ---------------------------------------------
    # Step 4 : build remaining ALT
    # ---------------------------------------------
    if OPERANDS == []:
        return None
    
    if len(OPERANDS) == 1:

        result = operand_to_strict(OPERANDS[0], current_level)

    else:

        result = Node(
            "alt",
            operands=[
                operand_to_strict(op, current_level)
                for op in OPERANDS
            ]
        )
        
        if has_empty:
 
            result = Node(
                "opt",
                operands=[result]
            )
    if opt_prefix:

        result = Node(
            "strict",
            operands=[
                Node(
                    "opt",
                    operands=[operand_to_strict(opt_prefix, current_level)]
                ),
                result
            ]
        )
        
        if has_empty:
 
            result = Node(
                "opt",
                operands=[result]
            )
        
    if has_orgEmpty:
        result = Node(
            "opt",
            operands=[result]
        )
    return normalize_node(result)

def refine_alt_structure(operands, current_level):
    """
    Build an alt/opt structure for the operands (identifier lists, one per
    trace) of a segment group.

    The stem-factoring heuristic below may generalize (accept combinations
    not observed), but it must accept every observed operand. When it does
    not, fall back to the exact structure: alt of the distinct operands,
    wrapped in opt if some trace has an empty segment.
    """

    structure = _refine_alt_structure_heuristic(
        copy.deepcopy(operands), current_level
    )

    if all(accepts(structure, op) for op in operands):
        return structure

    print('alt heuristic dropped operands, using exact alt:', structure)
    return exact_alt_structure(operands, current_level)


def exact_alt_structure(operands, current_level):

    distinct = remove_recurring_operands(
        [list(op) for op in operands if op]
    )

    if not distinct:
        return None

    if len(distinct) == 1:
        result = operand_to_strict(distinct[0], current_level)
    else:
        result = Node(
            "alt",
            operands=[
                operand_to_strict(op, current_level)
                for op in distinct
            ]
        )

    if any(not op for op in operands):
        result = Node("opt", operands=[result])

    return normalize_node(result)


def _refine_alt_structure_heuristic(operands, current_level):
    
    has_orgEmpty = any(len(op) == 0 for op in operands)

    if has_orgEmpty:
        print ('haaaaaaaaaaaaaas emmmmmmmmmmmmpty')
        operands = [op for op in operands if op]
    
    # ---------------------------------------------
    # Step 1 : remove duplicate operands
    # ---------------------------------------------
    operands = remove_recurring_operands(operands)
    print ('delete duplicate get:', operands)
    if len(operands) == 1:
        print ('Onnnnnnnnnnnnnnnnnnne Oppppppppppppppppppreand')

        fragment = operand_to_strict(operands[0], current_level)

        if has_orgEmpty:
            return normalize_node(
                Node(
                    "opt",
                    operands=[fragment]
                ))
        print ('...............................................frag: ',fragment)    
        # return fragment
        return normalize_node(fragment)

    # ---------------------------------------------
    # Step 2 : extract optional subsequences
    # ---------------------------------------------
    operands, opt_prefix = remove_opt_subseqs(operands)
    operands = remove_recurring_operands(operands)
    # print ('extract opt subseq: oper:',operands,' optprefix: ',opt_prefix)
    left_chain = []
    right_chain = []
    
    left, right = None, None
    left, countl = left_stem(operands)
    right, countr = right_stem(operands)
    keepOperands =[]
        # countl = countl if countl is not None else 0
        # countr = countr if countr is not None else 0
        
    if left is not None and (countl >= countr):
        print ('...................... left ...................')
        mainoperands = operands
        for op in operands:
            if op and op[0] == left:
                op.pop(0)
                keepOperands.append(op)
            elif not op:
                keepOperands.append(op)

        changed = True
        
        rest_operands = []
        rest_removed = []
        
        for op in keepOperands:
            rest_operands = []
            if op:
                for oper in mainoperands:
                    removed, remained = extract_sublist(op, oper)
                    rest_operands.append(remained)
                    rest_removed.append(removed)
                mainoperands = rest_operands
        
        
        if countl == len (operands):
            left_chain.append(left)
            
            left_nodes = [
                Node("message", value=x)
                    for x in left_chain
                ]
            return Node(
                "strict",
                
                operands= left_nodes + [recurse_stem (operands, current_level, rest_operands)]
            )
        else:
            operands = remove_recurring_operands(operands)
            # operands, _ = remove_opt_subseqs(operands)
            print ('operands: ',operands)
            # keepOperands.append(op)
            operands = remove_recurring_operands(keepOperands)
            print ('operands keep: ',operands)
            
            OPERANDS =[]
            has_empty = False
            for op in operands:
                if op != []:
                    OPERANDS.append(op)
                else:
                    has_empty =True
            print ('has empty: ', has_empty)
            # ---------------------------------------------
            # Step 4 : build remaining ALT
            # ---------------------------------------------
            if OPERANDS == []:
                return None
            
            if len(OPERANDS) == 1:

                result = operand_to_strict(OPERANDS[0], current_level)

            else:

                result = Node(
                    "alt",
                    operands=[
                        operand_to_strict(op, current_level)
                        for op in OPERANDS
                    ]
                )
                
                if has_empty:
        
                    result = Node(
                        "opt",
                        operands=[result]
                    )
            print ('...............................................rest_operands: ',rest_operands)  
            print (result,' result...............................................operands: ',operands)  
            if len (rest_operands)>0:
                return Node(
                                "strict",
                                
                                operands =[recurse_stem(rest_operands, current_level,rest_operands)] + 
                                [recurse_stem(operands, current_level,rest_operands)] + [result])
            else:
                return Node(
                                "strict",
                                
                                operands = [recurse_stem(operands, current_level,rest_operands)] + [result])
            
        # operands = remove_recurring_operands(operands)
    # print('000000000:     ',operands,' left: ', left,' lcount:',countl, ' rightstem: ',right, 'rcount:',countr)
    if right is not None and countr > countl:
        print ('...................... right ...................')
        # if countr == len (operands):
        #     right_chain.insert(0, right)
        mainoperands = copy.deepcopy(operands)
        
        for op in operands:
            if op and op[-1] == right:
                op.pop()
                keepOperands.append(op)
            elif not op:
                keepOperands.append(op)
                
        rest_operands = []
        rest_removed = []
        mainoperands = operands
        
        for op in keepOperands:
            rest_operands = []
            if op:
                for oper in mainoperands:
                    removed, remained = extract_sublist(op, oper)
                    rest_operands.append(remained)
                    rest_removed.append(removed)
                mainoperands = rest_operands
                
        if countr == len (mainoperands):
            right_chain.insert(0, right)
            
            # left_nodes = [
            #     Node("message", value=x)
            #         for x in left_chain
            #     ]
            # return Node(
            #     "strict",
                
            #     operands=left_nodes + recurse_stem (operands)
            # )
            right_nodes = [
                Node("message", value=x)
                for x in right_chain
            ]
            
            # if result.operator == "strict":
            #     children = result.operands
            # else:
            #     children = [result]

            result = Node(
                "strict",
                operands = [recurse_stem (operands, current_level,rest_operands)] + right_nodes
            )
            print ('rigt result refine:', result)
            return normalize_node(result)
        else:
            operands = remove_recurring_operands(operands)
            # operands, _ = remove_opt_subseqs(operands)
            print ('operands: ',operands)
            # keepOperands.append(op)
            operands = remove_recurring_operands(keepOperands)
            print ('operands keep: ',operands)
            OPERANDS =[]
            has_empty = False
            for op in operands:
                if op != []:
                    OPERANDS.append(op)
                else:
                    has_empty =True
            print ('has empty: ', has_empty)
            # ---------------------------------------------
            # Step 4 : build remaining ALT
            # ---------------------------------------------
            if OPERANDS == []:
                return None
            
            if len(OPERANDS) == 1:

                result = operand_to_strict(OPERANDS[0], current_level)

            else:

                result = Node(
                    "alt",
                    operands=[
                        operand_to_strict(op, current_level)
                        for op in OPERANDS
                    ]
                )
                
                if has_empty:
        
                    result = Node(
                        "opt",
                        operands=[result]
                    )
            return Node(
                            "strict",
                            
                            operands = [result] + [recurse_stem(operands, current_level, rest_operands)])
        
        
        # changed = True
        # print('111111111:     ',operands)
    

    # ---------------------------------------------
    # Step 3 : fixed-point refinement
    # ---------------------------------------------
    # while True:
        
    #     changed = False
    #     left, right = None, None
    #     left, countl = left_stem(operands)
    #     right, countr = right_stem(operands)
    #     keepOperands =[]
    #     # countl = countl if countl is not None else 0
    #     # countr = countr if countr is not None else 0
        
    #     if left is not None and (countl >= countr):
    #         # if countl == len (operands):
    #         #     left_chain.append(left)

    #         for op in operands:
    #             if op and op[0] == left:
    #                 op.pop(0)
    #                 keepOperands.append(op)
    #             elif not op:
    #                 keepOperands.append(op)

    #         changed = True

    #     # operands = remove_recurring_operands(operands)
    #     print('000000000:     ',operands,' left: ', left,' lcount:',countl, ' rightstem: ',right, 'rcount:',countr)
    #     if right is not None and countr > countl:
    #         # if countr == len (operands):
    #         #     right_chain.insert(0, right)

    #         for op in operands:
    #             if op and op[-1] == right:
    #                 op.pop()
    #                 keepOperands.append(op)
    #             elif not op:
    #                 keepOperands.append(op)

    #         changed = True
    #         print('111111111:     ',operands)

    #     if not changed:
    #         break
    #     # if changed :
            
    #     operands = remove_recurring_operands(operands)
    #     # operands, _ = remove_opt_subseqs(operands)
    #     print ('operands: ',operands)
    #     # keepOperands.append(op)
    #     operands = remove_recurring_operands(keepOperands)
    #     print ('operands keep: ',operands)
        
    OPERANDS =[]
    has_empty = False
    for op in operands:
        if op != []:
            OPERANDS.append(op)
        else:
            has_empty =True
    print ('has empty: ', has_empty)
    # ---------------------------------------------
    # Step 4 : build remaining ALT
    # ---------------------------------------------
    if OPERANDS == []:
        return None
    
    if len(OPERANDS) == 1:

        result = operand_to_strict(OPERANDS[0], current_level)

    else:

        result = Node(
            "alt",
            operands=[
                operand_to_strict(op, current_level)
                for op in OPERANDS
            ]
        )
        
        if has_empty:
 
            result = Node(
                "opt",
                operands=[result]
            )
    
    # ---------------------------------------------
    # Step 5 : prepend left stems
    # # ---------------------------------------------
    # if left_chain:

    #     left_nodes = [
    #         Node("message", value=x)
    #         for x in left_chain
    #     ]

    #     result = Node(
    #         "strict",
    #         operands=left_nodes + [result]
    #     )

    # ---------------------------------------------
    # Step 6 : append right stems
    # ---------------------------------------------
    # if right_chain:

    #     right_nodes = [
    #         Node("message", value=x)
    #         for x in right_chain
    #     ]

    #     if result.operator == "strict":
    #         children = result.operands
    #     else:
    #         children = [result]

    #     result = Node(
    #         "strict",
    #         operands=children + right_nodes
    #     )

    # ---------------------------------------------
    # Step 7 : optional prefix
    # ---------------------------------------------
    if opt_prefix:

        result = Node(
            "strict",
            operands=[
                Node(
                    "opt",
                    operands=[operand_to_strict(opt_prefix, current_level)]
                ),
                result
            ]
        )
        
        if has_empty:
 
            result = Node(
                "opt",
                operands=[result]
            )
        
    if has_orgEmpty:
        result = Node(
            "opt",
            operands=[result]
        )
    return normalize_node(result)

