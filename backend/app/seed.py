"""Cria dados de demonstração: o apartamento do PDF com quatro moradores.

Uso: python -m app.seed
Senha de todos: senha-demo-123
"""

import unicodedata

from sqlalchemy import select

from . import clock
from .db import SessionLocal
from .models import Apartment, Membership, Role, User
from .presets import apply_preset
from .security import generate_invite_code, hash_password
from .services import SlotSpec, add_member_to_rules, current_rules, update_rule

PASSWORD = "senha-demo-123"
PEOPLE = [("Matheus", 0), ("Stênio", 1), ("João Vitor", 3), ("Gilvaldo", 4)]


def main() -> None:
    db = SessionLocal()
    # @demo.com era o domínio antigo das contas de demonstração
    if db.scalar(select(User).where(User.email.in_(["matheus@example.com", "matheus@demo.com"]))):
        print("Os dados de demonstração já existem.")
        return

    apt = Apartment(name="Apto da residência (demo)", invite_code=generate_invite_code())
    db.add(apt)
    db.flush()
    today = clock.today_in(apt.timezone)

    memberships = []
    for i, (name, _) in enumerate(PEOPLE):
        first = unicodedata.normalize("NFKD", name.split()[0].lower())
        # example.com é reservado: nunca recebe e-mail de verdade
        email = "".join(c for c in first if c.isascii()) + "@example.com"
        user = User(
            name=name, email=email, password_hash=hash_password(PASSWORD), email_verified_at=clock.utcnow_naive()
        )
        db.add(user)
        db.flush()
        m = Membership(user_id=user.id, apartment_id=apt.id, role=Role.admin if i == 0 else Role.member)
        db.add(m)
        db.flush()
        if i == 0:
            apply_preset(db, "republica", apt.id, m, today)
        else:
            add_member_to_rules(db, m, today)
        memberships.append(m)

    weekly = next(r for r in current_rules(db, apt.id, today) if r.name == "Limpeza da semana")
    days = {m.id: wd for m, (_, wd) in zip(memberships, PEOPLE)}
    update_rule(db, weekly, today, slots=[SlotSpec(s.membership_id, days[s.membership_id]) for s in weekly.slots])

    # Ordem do fim de semana do PDF: Stênio, João Vitor, Gilvaldo, Matheus
    order = [memberships[1], memberships[2], memberships[3], memberships[0]]
    for rule in current_rules(db, apt.id, today):
        if rule.name in ("Fim de semana", "Banheiro"):
            update_rule(db, rule, today, slots=[SlotSpec(m.id) for m in order])

    db.commit()
    print(f"Apartamento criado. Código de convite: {apt.invite_code}")
    print("Logins: matheus@example.com, stenio@example.com, joao@example.com, gilvaldo@example.com")
    print(f"Senha de todos: {PASSWORD}")


if __name__ == "__main__":
    main()
