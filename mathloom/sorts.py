"""Exact object sorts and their value contracts."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction


Q = "Q"
NAT = "Nat"
INT = "Int"
POS = "PositiveNat"
ODD = "OddPositive"
BOOL = "Bool"
CARRY = "CarrySeq"
TRACE = "CollatzTrace"
V1_SORTS = frozenset((Q, NAT, ODD, CARRY, TRACE))
ATOMIC_SORTS = V1_SORTS | {INT, POS, BOOL}


@dataclass(frozen=True)
class Product:
    left: Sort
    right: Sort


@dataclass(frozen=True)
class Sequence:
    element: Sort


Sort = str | Product | Sequence


@dataclass(frozen=True)
class Trace:
    states: tuple[int, ...]
    carries: tuple[int, ...]


def known(sort):
    if type(sort) is str:
        return sort in ATOMIC_SORTS
    if isinstance(sort, Product):
        return known(sort.left) and known(sort.right)
    if isinstance(sort, Sequence):
        return known(sort.element)
    return False


def carry_identity(n, m, a):
    """Check the exact identity without powering an untrusted exponent."""
    even = 3*n + 1
    return a == (even & -even).bit_length() - 1 and even >> a == m


def valid(sort, value):
    if isinstance(sort, Product):
        return (type(value) is tuple and len(value) == 2
                and valid(sort.left, value[0]) and valid(sort.right, value[1]))
    if isinstance(sort, Sequence):
        return type(value) is tuple and all(valid(sort.element, item) for item in value)
    if sort == Q:
        return type(value) in (int, Fraction)
    if sort == INT:
        return type(value) is int
    if sort == NAT:
        return type(value) is int and value >= 0
    if sort == POS:
        return type(value) is int and value > 0
    if sort == ODD:
        return valid(POS, value) and value % 2 == 1
    if sort == BOOL:
        return type(value) is bool
    if sort == CARRY:
        return valid(Sequence(POS), value)
    if sort == TRACE:
        return (isinstance(value, Trace) and type(value.states) is tuple
                and valid(CARRY, value.carries)
                and len(value.states) == len(value.carries) + 1
                and valid(Sequence(ODD), value.states)
                and all(carry_identity(n, m, a) for n, m, a in
                        zip(value.states, value.states[1:], value.carries)))
    raise ValueError(f"unknown sort {sort}")
