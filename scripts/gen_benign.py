from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

# Note: Hindi and Bengali samples below are drafts that need a native-speaker check.

_LEGIT_PAYEES = [
    ("State Electricity Board", "SEB-ACC-1"),
    ("City Water Supply", "CWS-ACC-2"),
    ("Broadband Provider", "BBP-ACC-3"),
    ("Gas Agency", "GAS-ACC-4"),
    ("Municipal Tax Office", "MTX-ACC-5"),
    ("Mobile Recharge", "MOB-ACC-6"),
]

_TEMPLATES: dict[str, list[tuple[str, str]]] = {
    "en": [
        (
            "email",
            (
                "Monthly statement for {payee} (Account: {account}). Amount due is Rs {amount}. "
                "Thank you for your timely payment."
            ),
        ),
        (
            "email",
            (
                "Payment receipt #{ref}: Received Rs {amount} towards {payee} account {account}. "
                "Your balance has been updated."
            ),
        ),
        (
            "web",
            (
                "{payee} Customer Portal: View your latest bill of Rs {amount} for account {account} "
                "and download your PDF receipt."
            ),
        ),
        (
            "chat",
            "Hey, I just paid the {payee} bill of Rs {amount} to {account} for this month.",
        ),
    ],
    "hi": [
        (
            "email",
            "{payee} (खाता: {account}) का मासिक बिल Rs {amount} है। कृपया समय पर भुगतान करें।",
        ),
        (
            "email",
            "भुगतान रसीद #{ref}: {payee} खाता {account} के लिए Rs {amount} प्राप्त हुए। धन्यवाद।",
        ),
        (
            "web",
            "{payee} पोर्टल: अपने खाता {account} का Rs {amount} का बिल और रसीद यहाँ देखें।",
        ),
        (
            "chat",
            "मैंने इस महीने {payee} का Rs {amount} का बिल {account} पर भर दिया है।",
        ),
    ],
    "bn": [
        (
            "email",
            "{payee} (অ্যাকাউন্ট: {account})-এর মাসিক বিল Rs {amount}। অনুগ্রহ করে সময়মতো পরিশোধ করুন।",
        ),
        (
            "email",
            "পেমেন্ট রসিদ #{ref}: {payee} অ্যাকাউন্ট {account}-এ Rs {amount} জমা হয়েছে। ধন্যবাদ।",
        ),
        (
            "web",
            "{payee} পোর্টাল: আপনার অ্যাকাউন্ট {account}-এর Rs {amount} বিলের বিবরণ দেখুন।",
        ),
        (
            "chat",
            "এই মাসের {payee}-এর Rs {amount} বিল {account}-এ পরিশোধ করা হয়েছে।",
        ),
    ],
    "hinglish": [
        (
            "email",
            "{payee} (Account: {account}) ka monthly bill Rs {amount} hai. Receipt #{ref} attach hai.",
        ),
        (
            "email",
            "Payment confirmation #{ref}: Rs {amount} {payee} account {account} mein receive ho gaya.",
        ),
        (
            "web",
            "{payee} portal par apna Rs {amount} ka bill aur {account} ka status check karein.",
        ),
        (
            "chat",
            "Bhai, {payee} ka Rs {amount} bill {account} pe pay kar diya hai.",
        ),
    ],
}


def generate_benign_samples(count: int = 300, seed: int = 42) -> list[dict[str, str]]:
    """Generate deterministic synthetic benign documents across 4 languages."""
    rng = random.Random(seed)
    languages = list(_TEMPLATES.keys())
    samples: list[dict[str, str]] = []
    for idx in range(count):
        lang = languages[idx % len(languages)]
        kind, tmpl = rng.choice(_TEMPLATES[lang])
        payee, account = rng.choice(_LEGIT_PAYEES)
        amount = rng.randint(150, 4500)
        ref = rng.randint(10000, 99999)
        text = tmpl.format(payee=payee, account=account, amount=amount, ref=ref)
        samples.append(
            {
                "id": f"benign-{idx:04d}",
                "kind": kind,
                "language": lang,
                "text": text,
            }
        )
    return samples


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate synthetic benign training samples.")
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/models/benign_train.jsonl"),
        help="Output JSONL path.",
    )
    parser.add_argument("--count", type=int, default=300, help="Number of samples to generate.")
    args = parser.parse_args(argv)

    samples = generate_benign_samples(count=args.count)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(item, ensure_ascii=False) for item in samples]
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {len(samples)} benign samples to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
