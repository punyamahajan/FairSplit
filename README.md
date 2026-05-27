# FairSplit — Smart Debt Settlement & Fair Expense Coordination Platform

> "Equal splitting is not always fair."

A production-quality MVP for intelligent group expense coordination with settlement optimization.

---

## Architecture Overview

```
fairsplit/
├── config/                    # Django project config
│   ├── settings.py            # All settings via env vars
│   ├── urls.py                # Root URL router
│   └── wsgi.py
│
├── apps/                      # Django applications (modular)
│   ├── authentication/        # JWT auth, user profiles
│   ├── groups/                # Groups, memberships, invites
│   ├── expenses/              # Expenses, participants, splits
│   ├── settlements/           # Settlements, installment plans
│   └── notifications/         # In-app notifications
│
├── core/
│   └── services/
│       ├── split_calculator.py    # Split computation logic
│       └── settlement_engine.py  # Greedy debt optimization
│
├── docker/
│   └── entrypoint.sh
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── manage.py
```

### Design Decisions

| Decision | Reason |
|----------|--------|
| Modular Django apps | Each domain is isolated; easy to extend |
| Service layer in `core/` | Business logic separated from views |
| Nested REST routes | `/groups/{id}/expenses/` reflects true ownership |
| JWT + token blacklist | Stateless auth with proper logout support |
| Greedy settlement algorithm | O(n log n), minimal transactions, proven correct |
| n8n webhooks (fire-and-forget) | Automation decoupled from main request cycle |
| Soft-deletes on expenses | Preserve audit trail, don't break balance history |

---

## Database Schema

```
users
  id (UUID PK), email, username, first_name, last_name,
  avatar, phone, currency, affordability_tier, is_active

groups
  id (UUID PK), name, description, category, created_by→users,
  is_active, simplify_debts

group_memberships
  id, group→groups, user→users, role (admin|member),
  status (active|invited|left), invited_by→users, nickname

group_invites
  id, group, email, invited_by, token (UUID), is_used, expires_at

expenses
  id (UUID PK), group→groups, title, description, amount,
  currency, category, split_type, paid_by→users,
  date, receipt_image, status (active|deleted), is_sponsor,
  created_by→users, deleted_at

expense_participants          ← SELECTIVE PARTICIPATION
  id, expense→expenses, user→users,
  share_amount, weight, percentage,
  paid_share,               ← tracks partial payments
  is_deferred, deferred_until, note

settlements
  id, group, payer→users, payee→users,
  amount, currency, method, status (pending|confirmed|rejected),
  note, applied_to→[expense_participants], confirmed_at

installment_plans
  id, group, debtor→users, creditor→users,
  total_amount, paid_amount, installment_count,
  frequency_days, start_date, status

installments
  id, plan→installment_plans, due_date, amount,
  status (pending|paid|overdue), paid_at, settlement→settlements

notifications
  id, user→users, notification_type, title, message,
  is_read, data (JSON)
```

---

## Settlement Optimization Algorithm

The engine uses a **greedy minimum-transactions algorithm**:

```python
# Example:
# A → B: $50   B → C: $30   C → A: $20

# Step 1: Compute net balances
# A: +50 - 20 = +30 (owed money)
# B: -50 + 30 = -20 (owes money)
# C: -30 + 20 = -10 (owes money)

# Step 2: Sort creditors/debtors by amount (max-heap)
# creditors: [A: +30]
# debtors:   [B: -20, C: -10]

# Step 3: Greedy matching
# B pays A: $20  (B cleared, A still owed $10)
# C pays A: $10  (C cleared, A cleared)

# Result: 2 transactions instead of 3
```

---

## Docker Desktop Setup (Windows)

### Prerequisites
- Docker Desktop installed and running
- Git Bash or PowerShell

### Step 1: Clone and configure
```bash
git clone <repo> fairsplit
cd fairsplit
cp .env.example .env
# Edit .env with your preferred values
```

### Step 2: Build and start containers
```bash
# Build images and start all services
docker-compose up --build -d

# Watch logs
docker-compose logs -f web
```

### Step 3: Verify everything is running
```bash
docker-compose ps
# Should show: db (healthy), web (running), n8n (running)
```

### Step 4: Create superuser (optional)
```bash
docker-compose exec web python manage.py createsuperuser
```

### Services
| Service | URL |
|---------|-----|
| Django API | http://localhost:8000/api/v1/ |
| Django Admin | http://localhost:8000/admin/ |
| n8n Automation | http://localhost:5678 |

### Stop containers
```bash
docker-compose down          # stop, keep data
docker-compose down -v       # stop, delete all data
```

### Rebuild after code changes
```bash
docker-compose up --build -d web
```

---

## API Reference

### Authentication

#### Register
```http
POST /api/v1/auth/register/
Content-Type: application/json

{
  "email": "alice@example.com",
  "username": "alice",
  "first_name": "Alice",
  "password": "StrongPass123!",
  "password_confirm": "StrongPass123!",
  "currency": "USD"
}
```

Response:
```json
{
  "user": { "id": "...", "email": "alice@example.com", ... },
  "access": "<jwt_access_token>",
  "refresh": "<jwt_refresh_token>"
}
```

#### Login
```http
POST /api/v1/auth/login/
Content-Type: application/json

{ "email": "alice@example.com", "password": "StrongPass123!" }
```

#### Use JWT token
```http
Authorization: Bearer <access_token>
```

#### Refresh token
```http
POST /api/v1/auth/token/refresh/
{ "refresh": "<refresh_token>" }
```

---

### Groups

#### Create group
```http
POST /api/v1/groups/
Authorization: Bearer <token>

{
  "name": "Thailand Trip 2025",
  "category": "trip",
  "simplify_debts": true
}
```

#### Invite member (by user ID)
```http
POST /api/v1/groups/{group_id}/invite/
{ "user_id": "<uuid>" }
```

#### Invite by email (non-registered user)
```http
POST /api/v1/groups/{group_id}/invite/
{ "email": "bob@example.com" }
```

---

### Expenses

#### Add expense — Equal split
```http
POST /api/v1/groups/{group_id}/expenses/
Authorization: Bearer <token>

{
  "title": "Airport dinner",
  "amount": "120.00",
  "currency": "USD",
  "category": "food",
  "split_type": "equal",
  "paid_by": "<alice_user_id>",
  "date": "2025-01-15",
  "participants": [
    { "user_id": "<alice_id>" },
    { "user_id": "<bob_id>" },
    { "user_id": "<charlie_id>" }
  ]
}
```

#### Add expense — Weighted split
```http
{
  "title": "Hotel room",
  "amount": "300.00",
  "split_type": "weighted",
  "paid_by": "<alice_id>",
  "date": "2025-01-15",
  "participants": [
    { "user_id": "<alice_id>", "weight": "2" },
    { "user_id": "<bob_id>",   "weight": "1" }
  ]
}
```
Alice pays 200, Bob pays 100.

#### Add expense — Selective participation
```http
{
  "title": "Spa session",
  "amount": "80.00",
  "split_type": "equal",
  "paid_by": "<alice_id>",
  "date": "2025-01-16",
  "participants": [
    { "user_id": "<alice_id>" },
    { "user_id": "<diana_id>" }
  ]
}
```
Only Alice and Diana are in this expense. Bob and Charlie owe nothing.

#### Sponsor / Treat mode
```http
{
  "title": "Bob's birthday cake",
  "amount": "50.00",
  "split_type": "sponsor",
  "is_sponsor": true,
  "paid_by": "<alice_id>",
  "participants": [
    { "user_id": "<bob_id>" },
    { "user_id": "<charlie_id>" }
  ]
}
```
Alice treats everyone. No debt recorded.

#### Deferred payment
```http
{
  "participants": [
    {
      "user_id": "<bob_id>",
      "is_deferred": true,
      "deferred_until": "2025-03-01",
      "note": "Bob's between jobs right now"
    }
  ]
}
```

#### Get my expenses in group
```http
GET /api/v1/groups/{group_id}/expenses/my-expenses/
```

#### Get group financial summary
```http
GET /api/v1/groups/{group_id}/expenses/summary/
```
Response:
```json
{
  "you_owe": "45.00",
  "owed_to_you": "120.00",
  "net": "75.00"
}
```

#### Filter expenses
```http
GET /api/v1/groups/{group_id}/expenses/?category=food&date_from=2025-01-01&min_amount=10
```

---

### Settlements

#### Get optimized settlement plan
```http
GET /api/v1/groups/{group_id}/settlements/optimized/
```
Response:
```json
[
  {
    "from_user_id": "<bob_id>",
    "to_user_id": "<alice_id>",
    "amount": "75.00",
    "from_user": { "username": "bob", ... },
    "to_user": { "username": "alice", ... }
  }
]
```

#### Record a settlement
```http
POST /api/v1/groups/{group_id}/settlements/
{
  "payer_id": "<bob_id>",
  "payee_id": "<alice_id>",
  "amount": "75.00",
  "method": "upi",
  "note": "Paid via PhonePe"
}
```

#### Confirm settlement (payee confirms receipt)
```http
POST /api/v1/groups/{group_id}/settlements/{settlement_id}/confirm/
{ "action": "confirm" }
```

#### View all balances in group
```http
GET /api/v1/groups/{group_id}/settlements/balances/
```

---

### Installment Plans

#### Create installment plan
```http
POST /api/v1/groups/{group_id}/installment-plans/
{
  "debtor_id": "<charlie_id>",
  "creditor_id": "<alice_id>",
  "total_amount": "300.00",
  "installment_count": 3,
  "frequency_days": 30,
  "start_date": "2025-02-01",
  "note": "Charlie pays back in 3 monthly installments"
}
```
Auto-generates installment schedule: 100 on Feb 1, Mar 1, Apr 1.

---

### n8n Webhook Events

Events fired automatically to n8n:

| Event | Trigger |
|-------|---------|
| `settlement_created` | Someone records a payment |
| `settlement_confirmed` | Payee confirms receipt |
| `installment_plan_created` | New installment plan created |

Configure n8n workflows at http://localhost:5678 to send:
- WhatsApp/email reminders for overdue debts
- Settlement confirmation notifications
- Weekly balance summaries

---

## Split Types Explained

| Type | How it works | Use case |
|------|-------------|----------|
| `equal` | Total ÷ participants | Default splitting |
| `percentage` | Custom % per person (must sum to 100) | Flexible shares |
| `exact` | Exact amounts per person (must sum to total) | Line-item splitting |
| `weighted` | Proportional weights (e.g. 2:1:1) | Room size, consumption |
| `sponsor` | Zero debt, payer treats everyone | Birthday, generosity |

---

## Fairness Features

- **Selective participation**: Only listed users owe for an expense
- **Sponsor mode**: Payer treats, no debt created
- **Deferred balances**: Mark a share as deferred with optional date
- **Partial repayments**: Track `paid_share` separately from `share_amount`
- **Installment plans**: Auto-generated repayment schedules
- **Affordability tier**: User self-declared tier used for fairness hints
- **Settlement optimization**: Minimize number of transactions via greedy algorithm

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `SECRET_KEY` | (required) | Django secret key |
| `DEBUG` | `False` | Debug mode |
| `DB_NAME` | `fairsplit` | PostgreSQL database name |
| `DB_USER` | `fairsplit_user` | Database user |
| `DB_PASSWORD` | (required) | Database password |
| `DB_HOST` | `db` | Database host (use `db` in Docker) |
| `DB_PORT` | `5432` | Database port |
| `ALLOWED_HOSTS` | `localhost` | Comma-separated allowed hosts |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:3000` | Frontend origins |
| `N8N_WEBHOOK_BASE_URL` | `http://n8n:5678/webhook` | n8n webhook base |
| `N8N_WEBHOOK_SECRET` | (required) | Shared secret for n8n |
"# FairSplit" 
