"""Unified gas experiment: measure per-operation gas on a deep SMT.

Tests deposit (SMT add), requestWithdrawal (SMT remove), slash (SMT remove +
Poseidon check), and claimWithdrawal (constant, no SMT ops).

Outputs CSV files to gas_results/ for plotting and regression analysis.
Run with:  ape test tests/test_gas_experiment.py -s
"""

import csv
import os
from typing import Any

import pytest
from utils import DAY, HOUR, AWAccount, poseidon, babyjub_public_key


# ── Experiment parameters ────────────────────────────────────────────
TREE_DEPTH = 32
NUM_OPS = 250
OUTPUT_DIR = "gas_results"
LOG_EVERY = 50
# ─────────────────────────────────────────────────────────────────────


def _make_account(accounts: Any, i: int) -> AWAccount:
    sk = 10_000 + i
    return AWAccount(
        eth=accounts[i % len(accounts)],
        stakeID=poseidon(poseidon(sk)),
        secret=sk,
        stakeSecret=poseidon(sk),
        netPK=babyjub_public_key(sk),
    )


def _write_csv(csv_path: str, rows: list[tuple[int, int]]) -> None:
    """Write rows incrementally (already flushed by caller)."""
    pass  # kept for reference; actual writing is inline for crash-safety


def _print_summary(op: str, gas_vals: list[int]) -> None:
    avg = sum(gas_vals) // len(gas_vals)
    mn, mx = min(gas_vals), max(gas_vals)
    print(f"\n{'='*60}")
    print(f"{op} gas (depth={TREE_DEPTH}, n={len(gas_vals)})")
    print(f"  avg: {avg:,}  min: {mn:,}  max: {mx:,}")
    print(f"{'='*60}")


@pytest.fixture(scope="module")
def deep_tree(accounts: Any, project: Any, compilers: Any, chain: Any) -> Any:
    """Deploy AetherWeavePrivate with a deeper Sparse Merkle Tree."""
    owner = accounts[0]
    libP1 = owner.deploy(project.PoseidonT2)
    libP2 = owner.deploy(project.PoseidonT3)
    libP3 = owner.deploy(project.PoseidonT4)
    compilers.solidity.add_library(libP1)
    compilers.solidity.add_library(libP2)
    compilers.solidity.add_library(libP3)

    contract = owner.deploy(
        project.AetherWeavePrivate,
        TREE_DEPTH,
        "1 Eth",
        DAY,
        HOUR,
        HOUR,
    )
    epoch_start = contract.nextEpochStartTime()
    chain.pending_timestamp = epoch_start + 1
    return contract


class TestGasExperiment:
    """Measure gas for all tree operations on a depth-{TREE_DEPTH} SMT."""

    def test_deposit_gas_curve(
        self, deep_tree: Any, accounts: Any, chain: Any
    ) -> None:
        """Insert NUM_OPS leaves, recording gas per insert."""
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        csv_path = os.path.join(
            OUTPUT_DIR, f"deposit_depth{TREE_DEPTH}_n{NUM_OPS}.csv"
        )

        gas_vals: list[int] = []
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["insert_index", "gas_used"])

            for i in range(NUM_OPS):
                acc = _make_account(accounts, i)
                receipt = deep_tree.deposit(
                    acc.stakeID, sender=acc.eth, value="1 Eth"
                )
                gas_vals.append(receipt.gas_used)
                writer.writerow([i + 1, receipt.gas_used])
                f.flush()
                chain.mine(1, timestamp=chain.pending_timestamp + 1)

                if (i + 1) % LOG_EVERY == 0:
                    print(f"  [deposit {i+1}/{NUM_OPS}] gas={receipt.gas_used}")

        _print_summary("deposit", gas_vals)
        print(f"  CSV: {csv_path}")

    def test_request_withdrawal_gas_curve(
        self, deep_tree: Any, accounts: Any, chain: Any
    ) -> None:
        """Deposit NUM_OPS, then requestWithdrawal all, recording gas."""
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        csv_path = os.path.join(
            OUTPUT_DIR,
            f"requestWithdrawal_depth{TREE_DEPTH}_n{NUM_OPS}.csv",
        )

        # Phase 1: deposit all
        accs: list[AWAccount] = []
        for i in range(NUM_OPS):
            acc = _make_account(accounts, i)
            accs.append(acc)
            deep_tree.deposit(acc.stakeID, sender=acc.eth, value="1 Eth")
            chain.mine(1, timestamp=chain.pending_timestamp + 1)

            if (i + 1) % LOG_EVERY == 0:
                print(f"  [reqWd deposit {i+1}/{NUM_OPS}]")

        # Phase 2: requestWithdrawal all
        gas_vals: list[int] = []
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["insert_index", "gas_used"])

            for i, acc in enumerate(accs):
                receipt = deep_tree.requestWithdrawal(
                    acc.stakeID, sender=acc.eth
                )
                gas_vals.append(receipt.gas_used)
                writer.writerow([i + 1, receipt.gas_used])
                f.flush()

                if (i + 1) % LOG_EVERY == 0:
                    print(
                        f"  [requestWithdrawal {i+1}/{NUM_OPS}] "
                        f"gas={receipt.gas_used}"
                    )

        _print_summary("requestWithdrawal", gas_vals)
        print(f"  CSV: {csv_path}")

    def test_slash_gas_curve(
        self, deep_tree: Any, accounts: Any, chain: Any
    ) -> None:
        """Deposit NUM_OPS, then slash all (deposited), recording gas."""
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        csv_path = os.path.join(
            OUTPUT_DIR, f"slash_depth{TREE_DEPTH}_n{NUM_OPS}.csv"
        )

        # Phase 1: deposit all
        accs: list[AWAccount] = []
        for i in range(NUM_OPS):
            acc = _make_account(accounts, i)
            accs.append(acc)
            deep_tree.deposit(acc.stakeID, sender=acc.eth, value="1 Eth")
            chain.mine(1, timestamp=chain.pending_timestamp + 1)

            if (i + 1) % LOG_EVERY == 0:
                print(f"  [slash deposit {i+1}/{NUM_OPS}]")

        # Phase 2: slash all (deposited state)
        gas_vals: list[int] = []
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["insert_index", "gas_used"])

            for i, acc in enumerate(accs):
                receipt = deep_tree.slash(
                    acc.stakeSecret, acc.stakeID, sender=accounts[0]
                )
                gas_vals.append(receipt.gas_used)
                writer.writerow([i + 1, receipt.gas_used])
                f.flush()

                if (i + 1) % LOG_EVERY == 0:
                    print(
                        f"  [slash {i+1}/{NUM_OPS}] gas={receipt.gas_used}"
                    )

        _print_summary("slash (deposited)", gas_vals)
        print(f"  CSV: {csv_path}")

    def test_claim_withdrawal_gas(
        self, deep_tree: Any, accounts: Any, chain: Any
    ) -> None:
        """Deposit NUM_OPS, requestWithdrawal all, fast-forward, claimWithdrawal all.

        claimWithdrawal is constant-cost (no SMT ops), but we write a CSV
        for completeness.
        """
        # Phase 1: deposit all
        accs: list[AWAccount] = []
        for i in range(NUM_OPS):
            acc = _make_account(accounts, i)
            accs.append(acc)
            deep_tree.deposit(acc.stakeID, sender=acc.eth, value="1 Eth")
            chain.mine(1, timestamp=chain.pending_timestamp + 1)

            if (i + 1) % LOG_EVERY == 0:
                print(f"  [claimWd deposit {i+1}/{NUM_OPS}]")

        # Phase 2: requestWithdrawal all
        for i, acc in enumerate(accs):
            deep_tree.requestWithdrawal(acc.stakeID, sender=acc.eth)

            if (i + 1) % LOG_EVERY == 0:
                print(f"  [claimWd reqWd {i+1}/{NUM_OPS}]")

        # Phase 3: fast-forward past withdrawal delay
        withdraw_time = HOUR + deep_tree.nextEpochStartTime() + 1
        chain.mine(1, timestamp=withdraw_time)

        # Phase 4: claimWithdrawal all
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        csv_path = os.path.join(
            OUTPUT_DIR, f"claimWithdrawal_depth{TREE_DEPTH}_n{NUM_OPS}.csv"
        )

        gas_vals: list[int] = []
        with open(csv_path, "w", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(["insert_index", "gas_used"])

            for i, acc in enumerate(accs):
                receipt = deep_tree.claimWithdrawal(
                    acc.stakeID, sender=acc.eth
                )
                gas_vals.append(receipt.gas_used)
                writer.writerow([i + 1, receipt.gas_used])
                f.flush()

                if (i + 1) % LOG_EVERY == 0:
                    print(
                        f"  [claimWithdrawal {i+1}/{NUM_OPS}] "
                        f"gas={receipt.gas_used}"
                    )

        _print_summary("claimWithdrawal", gas_vals)
        print(f"  CSV: {csv_path}")
