"""
FinBot QA Synthetic Data Generator (with Controlled Fault Injection)
-------------------------------------------------------------------
Generates a deterministic, privacy-safe dataset matching `packages/database/schema_v2.sql`
plus semi-structured `raw_gemini_payloads` for Data Quality Engineering practice.

Features:
- Deterministic via `--seed` (100% reproducible across local & CI/CD runs)
- PII masking mode (`--mask-pii`) for healthcare/finance compliance mindset
- Controlled defect injection (`--inject-defects`) covering all 6 DQ dimensions:
  1. Uniqueness   -> Duplicate webhook transactions
  2. Completeness -> NULL categories / blank descriptions
  3. Accuracy     -> Installment total & invoice sum mismatches
  4. Consistency  -> Orphan foreign keys (detected in Bronze/Silver)
  5. Validity     -> Negative credit limits, invalid enums, Gemini JSON schema drift
  6. Timeliness   -> Stale / late-arriving timestamps

Outputs:
- Clean or defect-injected CSV/JSONL files in `data-platform/seed/output/<mode>/`
- A ground-truth `manifest.json` summarizing exact row counts & injected defect counts
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import pandas as pd
from faker import Faker

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUT_DIR = BASE_DIR / "output"

STANDARD_CATEGORIES = [
    ("Alimentação", "utensils", "#EF4444"),
    ("Transporte", "car", "#3B82F6"),
    ("Lazer", "party-popper", "#F59E0B"),
    ("Cartão", "credit-card", "#8B5CF6"),
    ("Fixas", "home", "#10B981"),
    ("Renda", "wallet", "#22C55E"),
    ("Outros", "circle-ellipsis", "#64748B"),
]

EXPENSE_DESCRIPTIONS = {
    "Alimentação": ["Supermercado Pão de Açúcar", "Restaurante Kilo", "iFood Almoço", "Padaria Central", "Café Especial"],
    "Transporte": ["Uber Trabalho", "Posto Shell Gasolina", "Recarga Bilhete Único", "Estacionamento Shopping"],
    "Lazer": ["Cinema Cinemark", "Streaming Mensal", "Bar com Amigos", "Livraria Cultura"],
    "Fixas": ["Aluguel Apartamento", "Energia Elétrica", "Internet Fibra", "Condomínio", "Plano de Saúde"],
    "Outros": ["Farmácia Drogasil", "Amazon Compras", "Corte de Cabelo", "Presente Aniversário"],
}

INCOME_DESCRIPTIONS = ["Salário Mensal", "Consultoria Freelance", "Dividendos Mensais", "Reembolso Despesa"]


def deterministic_uuid(rng: random.Random) -> str:
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def mask_email(email: str) -> str:
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:8]
    return f"user_{digest}@masked.qa"


def mask_name(idx: int) -> str:
    return f"QA_Demo_User_{idx:02d}"


def money(value: float | Decimal) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def generate_dataset(
    seed: int = 42,
    num_users: int = 10,
    months: int = 6,
    inject_defects: bool = False,
    mask_pii: bool = True,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, Any]]:
    rng = random.Random(seed)
    fake = Faker("pt_BR")
    Faker.seed(seed)

    ref_date = date(2026, 11, 29)
    now_utc = datetime(2026, 11, 29, 12, 0, 0, tzinfo=timezone.utc)

    # 1. Categories
    categorias = []
    cat_by_name: dict[str, str] = {}
    for nome, icone, cor in STANDARD_CATEGORIES:
        cid = deterministic_uuid(rng)
        cat_by_name[nome] = cid
        categorias.append({"id": cid, "nome": nome, "icone": icone, "cor": cor})

    # 2. Users
    usuarios = []
    for i in range(1, num_users + 1):
        uid = deterministic_uuid(rng)
        raw_name = fake.name()
        raw_email = f"demo.user{i}@finbot.example"
        raw_tg = 100000000 + i * 137
        usuarios.append({
            "id": uid,
            "id_telegram": int(hashlib.sha256(str(raw_tg).encode()).hexdigest()[:9], 16) if mask_pii else raw_tg,
            "email": mask_email(raw_email) if mask_pii else raw_email,
            "nome": mask_name(i) if mask_pii else raw_name,
            "avatar_url": f"https://api.dicebear.com/7.x/initials/svg?seed=U{i:02d}",
            "data_criacao": (now_utc - timedelta(days=200 + i)).isoformat(),
        })

    # 3. Accounts, Cards, Invoices, Installments, Transactions, Debts, Goals, Insights, Notifications
    contas: list[dict[str, Any]] = []
    cartoes: list[dict[str, Any]] = []
    faturas: list[dict[str, Any]] = []
    parcelamentos: list[dict[str, Any]] = []
    transacoes: list[dict[str, Any]] = []
    dividas: list[dict[str, Any]] = []
    metas: list[dict[str, Any]] = []
    insights_ia: list[dict[str, Any]] = []
    notificacoes: list[dict[str, Any]] = []
    raw_gemini_payloads: list[dict[str, Any]] = []

    month_starts = []
    for m in range(months - 1, -1, -1):
        y = ref_date.year
        mo = ref_date.month - m
        while mo <= 0:
            mo += 12
            y -= 1
        month_starts.append(date(y, mo, 1))

    for user in usuarios:
        uid = user["id"]

        # 2 accounts per user
        acc_corrente_id = deterministic_uuid(rng)
        acc_poupanca_id = deterministic_uuid(rng)
        contas.append({
            "id": acc_corrente_id,
            "id_usuario": uid,
            "nome": "Conta Corrente Principal",
            "tipo": "corrente",
            "saldo": float(money(rng.uniform(1200, 14500))),
            "moeda": "BRL",
        })
        contas.append({
            "id": acc_poupanca_id,
            "id_usuario": uid,
            "nome": "Reserva de Emergência",
            "tipo": "poupanca",
            "saldo": float(money(rng.uniform(3000, 35000))),
            "moeda": "BRL",
        })

        # 1 credit card per user
        card_id = deterministic_uuid(rng)
        closing_day = rng.choice([5, 10, 15, 20])
        due_day = min(closing_day + 7, 28)
        cartoes.append({
            "id": card_id,
            "id_usuario": uid,
            "id_conta_vinculada": acc_corrente_id,
            "nome": rng.choice(["Nubank Ultravioleta", "Itaú Black", "C6 Carbon", "Inter Prime"]),
            "limite": float(money(rng.choice([5000, 8000, 12000, 20000]))),
            "dia_fechamento": closing_day,
            "dia_vencimento": due_day,
            "bandeira": rng.choice(["Mastercard", "Visa"]),
        })

        # Monthly invoices for this card
        user_faturas: dict[date, dict[str, Any]] = {}
        for ms in month_starts:
            fat_id = deterministic_uuid(rng)
            is_current = ms == month_starts[-1]
            status = "aberta" if is_current else "paga"
            fat = {
                "id": fat_id,
                "id_cartao": card_id,
                "mes_referencia": ms.isoformat(),
                "valor_total": Decimal("0.00"),
                "valor_pago": Decimal("0.00"),
                "status": status,
            }
            user_faturas[ms] = fat

        # Monthly regular income & expenses
        for ms in month_starts:
            # Salary income
            salary = money(rng.uniform(5500, 12500))
            tx_id = deterministic_uuid(rng)
            comp_date = ms.replace(day=5)
            reg_ts = datetime(comp_date.year, comp_date.month, comp_date.day, 9, 30, tzinfo=timezone.utc)
            transacoes.append({
                "id": tx_id,
                "id_usuario": uid,
                "id_conta": acc_corrente_id,
                "id_fatura": None,
                "id_categoria": cat_by_name["Renda"],
                "id_parcelamento": None,
                "parcela_atual": None,
                "descricao": "Salário Mensal",
                "valor": float(salary),
                "data_competencia": comp_date.isoformat(),
                "data_registro": reg_ts.isoformat(),
                "tag": "{salario,recorrente}",
                "confirmado": True,
            })

            # 6-10 regular expenses per month
            for _ in range(rng.randint(6, 10)):
                cat_name = rng.choice(["Alimentação", "Transporte", "Lazer", "Fixas", "Outros"])
                desc = rng.choice(EXPENSE_DESCRIPTIONS[cat_name])
                amount = money(rng.uniform(25, 650))
                day = rng.randint(1, 27)
                comp_date = ms.replace(day=day)
                reg_ts = datetime(comp_date.year, comp_date.month, comp_date.day, rng.randint(8, 22), rng.randint(0, 59), tzinfo=timezone.utc)
                is_credit = rng.random() < 0.45
                fat_id = user_faturas[ms]["id"] if is_credit else None
                acc_id = None if is_credit else acc_corrente_id

                if is_credit:
                    user_faturas[ms]["valor_total"] += amount

                tx_id = deterministic_uuid(rng)
                transacoes.append({
                    "id": tx_id,
                    "id_usuario": uid,
                    "id_conta": acc_id,
                    "id_fatura": fat_id,
                    "id_categoria": cat_by_name[cat_name],
                    "id_parcelamento": None,
                    "parcela_atual": None,
                    "descricao": desc,
                    "valor": float(-amount),
                    "data_competencia": comp_date.isoformat(),
                    "data_registro": reg_ts.isoformat(),
                    "tag": f"{{{cat_name.lower()}}}",
                    "confirmado": True,
                })

                # Record a matching Gemini raw JSON payload for ~30% of expenses
                if rng.random() < 0.30:
                    raw_gemini_payloads.append({
                        "payload_id": deterministic_uuid(rng),
                        "id_usuario": uid,
                        "schema_version": "v1.0",
                        "raw_json": json.dumps({
                            "transaction_id": tx_id,
                            "descricao": desc,
                            "valor": float(-amount),
                            "categoria": cat_name,
                            "tipo": "despesa",
                            "parcelas": 1,
                            "data_competencia": comp_date.isoformat(),
                            "confidence": round(rng.uniform(0.88, 0.99), 2),
                        }, ensure_ascii=False),
                        "created_at": reg_ts.isoformat(),
                    })

        # 1 installment plan per user (3 installments inside our 6-month window)
        parc_id = deterministic_uuid(rng)
        n_parc = 3
        per_installment = money(rng.uniform(180, 450))
        total_parc = per_installment * n_parc
        parc_desc = rng.choice(["Notebook Trabalho", "Smartphone Novo", "Passagem Aérea", "Curso de Dados"])
        parcelamentos.append({
            "id": parc_id,
            "total_parcelas": n_parc,
            "valor_total": float(total_parc),
            "descricao": parc_desc,
        })
        start_idx = 1  # starts in month 2 of our 6-month window
        for p in range(1, n_parc + 1):
            ms = month_starts[start_idx + p - 1]
            comp_date = ms.replace(day=12)
            reg_ts = datetime(comp_date.year, comp_date.month, comp_date.day, 14, 0, tzinfo=timezone.utc)
            user_faturas[ms]["valor_total"] += per_installment
            transacoes.append({
                "id": deterministic_uuid(rng),
                "id_usuario": uid,
                "id_conta": None,
                "id_fatura": user_faturas[ms]["id"],
                "id_categoria": cat_by_name["Cartão"],
                "id_parcelamento": parc_id,
                "parcela_atual": p,
                "descricao": f"{parc_desc} ({p}/{n_parc})",
                "valor": float(-per_installment),
                "data_competencia": comp_date.isoformat(),
                "data_registro": reg_ts.isoformat(),
                "tag": "{parcelado,cartao}",
                "confirmado": True,
            })

        # Finalize invoice totals
        for ms, fat in user_faturas.items():
            total_val = money(fat["valor_total"])
            fat["valor_total"] = float(total_val)
            fat["valor_pago"] = float(total_val) if fat["status"] == "paga" else 0.0
            faturas.append(fat)

        # 1 goal per user
        metas.append({
            "id": deterministic_uuid(rng),
            "id_usuario": uid,
            "id_categoria": cat_by_name["Alimentação"],
            "titulo": "Limite Mensal Alimentação",
            "valor_alvo": float(money(rng.choice([1200, 1500, 2000]))),
            "valor_atual": float(money(rng.uniform(400, 1400))),
            "data_limite": (ref_date + timedelta(days=30)).isoformat(),
            "tipo": "gasto",
        })

        # 1 debt per user
        dividas.append({
            "id": deterministic_uuid(rng),
            "id_usuario": uid,
            "credor_devedor": f"Parceiro_{rng.randint(1, 5)}",
            "tipo": rng.choice(["pagar", "receber"]),
            "valor_total": float(money(rng.uniform(200, 1500))),
            "valor_pago": 0.0,
            "vencimento": (ref_date + timedelta(days=15)).isoformat(),
            "status": "pendente",
        })

        # 1 AI insight + 1 notification
        insights_ia.append({
            "id": deterministic_uuid(rng),
            "id_usuario": uid,
            "tipo": "alerta",
            "titulo": "Gasto acima da média em Alimentação",
            "conteudo": "Seus gastos nesta categoria subiram 12% em relação ao mês anterior.",
            "score_impacto": rng.randint(2, 5),
            "lido": False,
            "criado_em": (now_utc - timedelta(hours=6)).isoformat(),
        })
        notificacoes.append({
            "id": deterministic_uuid(rng),
            "id_usuario": uid,
            "titulo": "Fatura próxima do vencimento",
            "mensagem": "Sua fatura mensal fecha em breve.",
            "canal": "telegram",
            "enviada": True,
            "data_envio": (now_utc - timedelta(hours=3)).isoformat(),
        })

    # -------------------------------------------------------------------------
    # CONTROLLED FAULT INJECTION (6 DQ DIMENSIONS)
    # -------------------------------------------------------------------------
    defect_log: dict[str, list[dict[str, Any]]] = {
        "uniqueness": [],
        "completeness": [],
        "accuracy": [],
        "consistency": [],
        "validity": [],
        "timeliness": [],
    }

    if inject_defects:
        # 1. UNIQUENESS: Duplicate 4 transactions (simulates Telegram webhook retry)
        for idx in range(4):
            dup = dict(transacoes[idx * 5])
            # Same business event (same user, desc, valor, data_competencia, data_registro)
            # 2 exact PK duplicates (caught in Bronze) + 2 natural-key duplicates with new UUID
            if idx >= 2:
                dup["id"] = deterministic_uuid(rng)
            transacoes.append(dup)
            defect_log["uniqueness"].append({
                "table": "transacoes",
                "record_id": dup["id"],
                "type": "exact_pk_duplicate" if idx < 2 else "natural_key_duplicate",
            })

        # 2. COMPLETENESS: 3 transactions missing category + 2 with blank description
        for idx in range(3):
            target = transacoes[25 + idx]
            target["id_categoria"] = None
            defect_log["completeness"].append({
                "table": "transacoes",
                "record_id": target["id"],
                "type": "null_id_categoria",
            })
        for idx in range(2):
            target = transacoes[30 + idx]
            target["descricao"] = ""
            defect_log["completeness"].append({
                "table": "transacoes",
                "record_id": target["id"],
                "type": "empty_descricao",
            })

        # 3. ACCURACY: Corrupt 2 installment parent totals & 2 invoice totals
        for idx in range(2):
            parcelamentos[idx]["valor_total"] = float(money(Decimal(str(parcelamentos[idx]["valor_total"])) + Decimal("150.00")))
            defect_log["accuracy"].append({
                "table": "parcelamentos",
                "record_id": parcelamentos[idx]["id"],
                "type": "installment_sum_mismatch (+150.00)",
            })
        for idx in range(2):
            faturas[idx]["valor_total"] = float(money(Decimal(str(faturas[idx]["valor_total"])) + Decimal("99.90")))
            defect_log["accuracy"].append({
                "table": "faturas",
                "record_id": faturas[idx]["id"],
                "type": "invoice_total_mismatch (+99.90)",
            })

        # 4. CONSISTENCY: 3 orphan foreign keys (non-existent fatura / category)
        for idx in range(3):
            orphan_tx = {
                "id": deterministic_uuid(rng),
                "id_usuario": usuarios[0]["id"],
                "id_conta": None,
                "id_fatura": "00000000-0000-0000-0000-000000000999",  # Orphan FK
                "id_categoria": cat_by_name["Outros"],
                "id_parcelamento": None,
                "parcela_atual": None,
                "descricao": f"Orphan Credit Tx #{idx + 1}",
                "valor": -42.50,
                "data_competencia": ref_date.isoformat(),
                "data_registro": now_utc.isoformat(),
                "tag": "{orphan}",
                "confirmado": True,
            }
            transacoes.append(orphan_tx)
            defect_log["consistency"].append({
                "table": "transacoes",
                "record_id": orphan_tx["id"],
                "type": "orphan_id_fatura",
            })

        # 5. VALIDITY: Negative card limit + future competence date + Gemini JSON schema drift
        cartoes[0]["limite"] = -2500.00
        defect_log["validity"].append({
            "table": "cartoes",
            "record_id": cartoes[0]["id"],
            "type": "negative_credit_limit",
        })
        future_tx = {
            "id": deterministic_uuid(rng),
            "id_usuario": usuarios[1]["id"],
            "id_conta": contas[2]["id"],
            "id_fatura": None,
            "id_categoria": cat_by_name["Lazer"],
            "id_parcelamento": None,
            "parcela_atual": None,
            "descricao": "Invalid Future Expense",
            "valor": -199.00,
            "data_competencia": "2035-01-15",
            "data_registro": now_utc.isoformat(),
            "tag": "{invalid_date}",
            "confirmado": True,
        }
        transacoes.append(future_tx)
        defect_log["validity"].append({
            "table": "transacoes",
            "record_id": future_tx["id"],
            "type": "unrealistic_future_date_2035",
        })

        # Gemini JSON Schema Drift (renamed field `valor` -> `amount`, string type, missing `categoria`)
        for idx in range(3):
            drift_id = deterministic_uuid(rng)
            raw_gemini_payloads.append({
                "payload_id": drift_id,
                "id_usuario": usuarios[idx]["id"],
                "schema_version": "v2.0-UNEXPECTED-DRIFT",
                "raw_json": json.dumps({
                    "transaction_id": deterministic_uuid(rng),
                    "description": "Drifted Gemini Output",
                    "amount": "R$ 89,90",  # String instead of numeric + renamed key!
                    "type": "expense",
                    # missing `categoria` and `data_competencia`
                }, ensure_ascii=False),
                "created_at": now_utc.isoformat(),
            })
            defect_log["validity"].append({
                "table": "raw_gemini_payloads",
                "record_id": drift_id,
                "type": "gemini_json_schema_drift",
            })

        # 6. TIMELINESS: 2 stale/late-arriving transactions (registered 45 days after competence)
        for idx in range(2):
            stale_tx = {
                "id": deterministic_uuid(rng),
                "id_usuario": usuarios[2]["id"],
                "id_conta": contas[4]["id"],
                "id_fatura": None,
                "id_categoria": cat_by_name["Transporte"],
                "id_parcelamento": None,
                "parcela_atual": None,
                "descricao": f"Late Arriving Settlement #{idx + 1}",
                "valor": -75.00,
                "data_competencia": (ref_date - timedelta(days=50)).isoformat(),
                "data_registro": (now_utc - timedelta(days=5)).isoformat(),
                "tag": "{late_arriving}",
                "confirmado": True,
            }
            transacoes.append(stale_tx)
            defect_log["timeliness"].append({
                "table": "transacoes",
                "record_id": stale_tx["id"],
                "type": "late_arriving_45_days",
            })

    tables = {
        "usuarios": usuarios,
        "categorias": categorias,
        "contas": contas,
        "cartoes": cartoes,
        "faturas": faturas,
        "parcelamentos": parcelamentos,
        "transacoes": transacoes,
        "dividas": dividas,
        "metas": metas,
        "insights_ia": insights_ia,
        "notificacoes": notificacoes,
        "raw_gemini_payloads": raw_gemini_payloads,
    }

    manifest = {
        "generated_at": now_utc.isoformat(),
        "seed": seed,
        "mode": "defects_injected" if inject_defects else "clean",
        "pii_masked": mask_pii,
        "row_counts": {name: len(rows) for name, rows in tables.items()},
        "total_rows": sum(len(rows) for rows in tables.values()),
        "injected_defects_summary": {dim: len(items) for dim, items in defect_log.items()},
        "total_injected_defects": sum(len(items) for items in defect_log.values()),
        "injected_defects_detail": defect_log,
    }

    return tables, manifest


def save_outputs(tables: dict[str, list[dict[str, Any]]], manifest: dict[str, Any], out_dir: Path) -> Path:
    mode_dir = out_dir / manifest["mode"]
    mode_dir.mkdir(parents=True, exist_ok=True)

    for table_name, rows in tables.items():
        df = pd.DataFrame(rows)
        df.to_csv(mode_dir / f"{table_name}.csv", index=False)

    with open(mode_dir / "manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return mode_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic FinBot QA datasets.")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed")
    parser.add_argument("--users", type=int, default=10, help="Number of synthetic users")
    parser.add_argument("--months", type=int, default=6, help="Months of transaction history")
    parser.add_argument("--inject-defects", action="store_true", help="Inject controlled 6-dimension DQ defects")
    parser.add_argument("--no-mask-pii", action="store_true", help="Disable PII masking (synthetic names only)")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory")
    args = parser.parse_args()

    tables, manifest = generate_dataset(
        seed=args.seed,
        num_users=args.users,
        months=args.months,
        inject_defects=args.inject_defects,
        mask_pii=not args.no_mask_pii,
    )
    saved_path = save_outputs(tables, manifest, args.out_dir)

    print(f"[OK] Generated '{manifest['mode']}' dataset at: {saved_path}")
    print(f"     Total rows: {manifest['total_rows']} across {len(tables)} tables")
    if args.inject_defects:
        print(f"     Injected defects ({manifest['total_injected_defects']} total): {manifest['injected_defects_summary']}")


if __name__ == "__main__":
    main()
