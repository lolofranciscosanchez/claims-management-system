"""
Generates the demo data loaded with the "dev" profile:
    src/main/resources/db/seed/R__demo_data.sql

Run it from the project root (Python 3.8+, standard library only):
    python database/seed/generate_demo_data.py

The random generator uses a fixed seed and all dates are fixed, so every run
writes exactly the same file. Change the script, run it again and commit both
files together.

How it works
  1. Create customers (with 1-3 services each) and employees.
  2. Create ~300 claim opening times between June and November 2026, plus a few
     customers that open many claims in 30 days.
  3. For each claim, in chronological order: pick a customer, service and
     category that respect BR-03 and BR-07, simulate its life cycle with the
     department's typical durations, and pick an agent that respects BR-02.
  4. Cut everything at SNAPSHOT: events after it have not happened yet, so the
     claims still open at that moment keep their current status.
  5. Write the SQL file.

The business rules the data follows (BR-01 to BR-07 and the state diagram of
SRS 2.3) are checked by SeedDataTest. All names, emails (example.com), document numbers ("DEMO-")
and line numbers are fictional.
"""

from __future__ import annotations  # allows "str | None" type hints on Python 3.8

import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

rng = random.Random(2026)  # fixed seed -> same data on every run

# Argentina uses UTC-3 all year (no daylight saving time).
BUENOS_AIRES = timezone(timedelta(hours=-3))

# The data describes the company as of this moment. Nothing happens after it.
SNAPSHOT = datetime(2026, 11, 30, 18, 0, tzinfo=BUENOS_AIRES)

# Claims opened per month (June to November 2026), without the "heavy" customers
# and the network incident below.
CLAIMS_PER_MONTH = {6: 36, 7: 38, 8: 40, 9: 44, 10: 46, 11: 48}

# A network incident from November 16 brings a spike of technical claims and
# overloads Technical Support: its claims wait longer to be assigned and take
# longer to solve, so at SNAPSHOT there is a backlog of open claims, many of
# them past their SLA.
INCIDENT_START = datetime(2026, 11, 16, tzinfo=BUENOS_AIRES)
INCIDENT_EXTRA_CLAIMS = 26
INCIDENT_CATEGORIES = ["SERVICE_OUTAGE", "NO_SIGNAL", "SLOW_INTERNET"]
INCIDENT_ASSIGNMENT_DELAY = (4, 12)
INCIDENT_SLOWDOWN = (4, 8)

# Argentine national holidays from June 2026 on, from the same API the
# application uses (Nager.Date: GET /api/v3/PublicHolidays/2026/AR).
HOLIDAYS = {
    date(2026, 6, 15), date(2026, 6, 20), date(2026, 7, 9), date(2026, 8, 17),
    date(2026, 10, 12), date(2026, 11, 23), date(2026, 12, 8), date(2026, 12, 25),
}

SLA_HOURS = {"CRITICAL": 8, "HIGH": 24, "MEDIUM": 48, "LOW": 72}  # BR-01
PRIORITIES = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]

# Same rows as V2__reference_data.sql, plus which service types each category
# makes sense for and how often it happens (weight).
CATEGORIES = {
    # code:                 (department, default priority, service types, weight)
    "SERVICE_OUTAGE":       ("TECH", "CRITICAL", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 5),
    "NO_SIGNAL":            ("TECH", "HIGH", ["MOBILE", "TV"], 12),
    "EQUIPMENT_FAILURE":    ("TECH", "HIGH", ["INTERNET", "TV", "LANDLINE"], 10),
    "SLOW_INTERNET":        ("TECH", "MEDIUM", ["INTERNET", "MOBILE"], 14),
    "INSTALLATION_ISSUE":   ("TECH", "MEDIUM", ["INTERNET", "TV", "LANDLINE"], 7),
    "BILLING_ERROR":        ("BILLING", "HIGH", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 13),
    "DUPLICATE_CHARGE":     ("BILLING", "HIGH", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 8),
    "REFUND_REQUEST":       ("BILLING", "MEDIUM", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 9),
    "PLAN_CHANGE":          ("SALES", "LOW", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 14),
    "CANCELLATION_REQUEST": ("SALES", "MEDIUM", ["MOBILE", "INTERNET", "TV", "LANDLINE"], 8),
}

# Typical durations in hours (min, max). They make the departments' resolution
# times clearly different: Technical Support is slow, Sales is fast.
WAIT_FOR_ASSIGNMENT = {"TECH": (1, 12), "BILLING": (1, 8), "SALES": (0.5, 4)}
WORK_TIME = {"TECH": (12, 60), "BILLING": (4, 24), "SALES": (1, 8)}
PENDING_CUSTOMER_CHANCE = {"TECH": 0.30, "BILLING": 0.40, "SALES": 0.15}
# Urgent claims get worked on faster.
PRIORITY_SPEED = {"CRITICAL": 0.3, "HIGH": 0.7, "MEDIUM": 1.0, "LOW": 1.2}

# Some claims get stuck, so there is a backlog and SLA breaches: the supervisor
# takes days to assign them, or the work stalls (waiting for parts, a technician...).
BACKLOG_CHANCE = 0.10
BACKLOG_FACTOR = (5, 15)
STALLED_CHANCE = {"TECH": 0.15, "BILLING": 0.08, "SALES": 0.03}
STALLED_FACTOR = (4, 10)

REJECTION_CHANCE = 0.06
REOPEN_CHANCE = 0.08
PRIORITY_OVERRIDE_CHANCE = 0.08
AUTO_CLOSE_AFTER = timedelta(hours=72)  # "RESOLVED -> CLOSED: 72 h without reply"

REJECTION_NOTES = ["Duplicate of an existing claim.", "Not a valid claim: the service works as contracted."]
RESOLUTION_NOTES = {
    "TECH": ["Equipment replaced.", "Network node repaired.", "Line reconfigured remotely.", "Technician visit completed."],
    "BILLING": ["Invoice corrected.", "Credit note issued.", "Refund approved."],
    "SALES": ["Plan changed.", "Request processed."],
}

FIRST_NAMES = ["Lucía", "Mateo", "Valentina", "Santiago", "Martina", "Benjamín", "Catalina", "Joaquín",
               "Emilia", "Thiago", "Julieta", "Lautaro", "Florencia", "Ignacio", "Agustina", "Facundo",
               "Rocío", "Nicolás", "Milagros", "Gonzalo", "Abril", "Ezequiel", "Micaela", "Franco", "Paula"]
LAST_NAMES = ["Acosta", "Benítez", "Cabrera", "Domínguez", "Escobar", "Figueroa", "Giménez", "Ibarra",
              "Juárez", "Ledesma", "Maldonado", "Navarro", "Olmedo", "Peralta", "Quintero", "Ramos",
              "Sosa", "Toledo", "Vallejos", "Zárate"]

# Employees: one supervisor per department and an uneven number of agents.
# weight = share of the department's claims an agent gets (uneven workload).
EMPLOYEES = [
    # (full name, role, department, active, weight)
    ("Laura Méndez",    "SUPERVISOR", "TECH", True, 0),
    ("Martín Quiroga",  "AGENT", "TECH", True, 55),
    ("Sofía Herrera",   "AGENT", "TECH", True, 30),
    ("Tomás Aguirre",   "AGENT", "TECH", True, 15),
    ("Diego Ferreyra",  "AGENT", "TECH", False, 30),  # left the company, see INACTIVE_SINCE
    ("Carolina Ríos",   "SUPERVISOR", "BILLING", True, 0),
    ("Julián Paz",      "AGENT", "BILLING", True, 70),
    ("Valentina Ortiz", "AGENT", "BILLING", True, 30),
    ("Andrés Molina",   "SUPERVISOR", "SALES", True, 0),
    ("Camila Rojas",    "AGENT", "SALES", True, 100),
]
# The inactive agent only handled claims that were finished before this date.
INACTIVE_SINCE = datetime(2026, 9, 1, tzinfo=BUENOS_AIRES)

OUTPUT_FILE = Path("src/main/resources/db/seed/R__demo_data.sql")


# --- data structures -------------------------------------------------------------

@dataclass
class Customer:
    id: int
    document_number: str
    full_name: str
    email: str
    phone: str
    created_at: datetime
    services: list = field(default_factory=list)


@dataclass
class Service:
    id: int
    customer_id: int
    service_type: str
    number: str
    status: str
    start_date: date


@dataclass
class Employee:
    id: int
    full_name: str
    email: str
    role: str
    department: str
    active: bool
    weight: int


@dataclass
class Event:
    """One status change: the claim enters `status` at `at`."""
    status: str
    at: datetime
    actor: str  # CUSTOMER, SUPERVISOR, AGENT or SYSTEM
    note: str | None = None


@dataclass
class Comment:
    author_type: str  # CUSTOMER or EMPLOYEE
    author_name: str
    body: str
    created_at: datetime


@dataclass
class Claim:
    id: int
    claim_number: str
    customer: Customer
    service: Service
    category: str
    priority: str
    created_at: datetime
    sla_due_at: datetime
    events: list
    agent: Employee | None = None
    rating: int | None = None
    comments: list = field(default_factory=list)

    @property
    def department(self):
        return CATEGORIES[self.category][0]

    @property
    def finished_at(self):
        """When the claim reached CLOSED or REJECTED (None while it is still open)."""
        last = self.events[-1]
        return last.at if last.status in ("CLOSED", "REJECTED") else None


# --- helpers ---------------------------------------------------------------------

def hours(value):
    """Duration of `value` hours, rounded to whole minutes (at least one minute)."""
    return timedelta(minutes=max(1, round(value * 60)))


def is_business_day(day):
    return day.weekday() < 5 and day not in HOLIDAYS  # Monday=0 ... Friday=4


def start_of_next_day(moment):
    next_day = moment.date() + timedelta(days=1)
    return datetime.combine(next_day, time(0, 0), tzinfo=BUENOS_AIRES)


def add_business_hours(start, business_hours):
    """SLA due date (BR-01), following docs/process/flowchart-sla-calculation.

    Business days count their full 24 hours; weekends and holidays are skipped.
    """
    cursor = start
    remaining = timedelta(hours=business_hours)
    while True:
        if not is_business_day(cursor.date()):
            cursor = start_of_next_day(cursor)
            continue
        left_today = start_of_next_day(cursor) - cursor
        if remaining <= left_today:
            return cursor + remaining
        remaining -= left_today
        cursor = start_of_next_day(cursor)


def email_for(full_name):
    ascii_name = full_name.lower()
    for accented, plain in zip("áéíóúñ", "aeioun"):
        ascii_name = ascii_name.replace(accented, plain)
    return ascii_name.replace(" ", ".") + "@example.com"


def random_moment(day):
    """A moment on `day`, mostly during the day (07:00-23:00)."""
    minutes = rng.randint(7 * 60, 23 * 60 - 1)
    return datetime.combine(day, time(minutes // 60, minutes % 60), tzinfo=BUENOS_AIRES)


def random_date(first, last):
    return first + timedelta(days=rng.randint(0, (last - first).days))


# --- step 1: customers, services and employees ------------------------------------

def create_customers():
    names = [f"{first} {last}" for first in FIRST_NAMES for last in LAST_NAMES]
    rng.shuffle(names)
    customers = []
    service_id = 0
    for customer_id in range(1, 51):
        full_name = names[customer_id - 1]
        # Customers 1-46 joined before the data window; 47-50 joined in June-August 2026.
        if customer_id <= 46:
            first_start = random_date(date(2021, 1, 4), date(2026, 5, 15))
        else:
            first_start = random_date(date(2026, 6, 1), date(2026, 8, 31))
        customer = Customer(
            id=customer_id,
            document_number=f"DEMO-{customer_id:04d}",
            full_name=full_name,
            email=email_for(full_name),
            phone=f"+54 11 0000-{customer_id:04d}",
            created_at=datetime.combine(first_start, time(10, 0), tzinfo=BUENOS_AIRES),
        )
        service_types = rng.sample(["MOBILE", "INTERNET", "TV", "LANDLINE"], k=rng.choice([1, 2, 2, 3]))
        for index, service_type in enumerate(service_types):
            service_id += 1
            # The first service is always usable, so every customer can open claims.
            if index == 0:
                status = "ACTIVE" if rng.random() < 0.9 else "SUSPENDED"
                start = first_start
            else:
                status = rng.choices(["ACTIVE", "SUSPENDED", "CANCELLED"], weights=[70, 12, 18])[0]
                start = min(random_date(first_start, first_start + timedelta(days=700)), date(2026, 10, 31))
            prefix = {"MOBILE": "MOB", "INTERNET": "INT", "TV": "TV", "LANDLINE": "LAN"}[service_type]
            customer.services.append(Service(service_id, customer_id, service_type,
                                             f"{prefix}-{service_id:06d}", status, start))
        customers.append(customer)
    return customers


def create_employees():
    return [Employee(index, name, email_for(name), role, department, active, weight)
            for index, (name, role, department, active, weight) in enumerate(EMPLOYEES, start=1)]


# --- step 2: when claims are opened ------------------------------------------------

def create_opening_times(customers):
    """Returns a sorted list of (opening time, customer, allowed categories).

    customer None means "pick any customer"; categories None means "any category".
    Four long-time customers open 5-6 claims within 30 days each (for the
    repeated-claims report), and the network incident adds technical claims.
    """
    openings = []
    for month, count in CLAIMS_PER_MONTH.items():
        first = date(2026, month, 1)
        last = date(2026, month + 1, 1) - timedelta(days=1)
        for _ in range(count):
            openings.append((random_moment(random_date(first, last)), None, None))

    heavy_customers = [c for c in customers[:46] if len(usable_services(c)) >= 2][:4]
    for customer in heavy_customers:
        window_start = random_date(date(2026, 6, 15), date(2026, 10, 15))
        for _ in range(rng.randint(5, 6)):
            moment = random_moment(random_date(window_start, window_start + timedelta(days=29)))
            openings.append((moment, customer, None))

    for _ in range(INCIDENT_EXTRA_CLAIMS):
        moment = random_moment(random_date(INCIDENT_START.date(), SNAPSHOT.date() - timedelta(days=1)))
        openings.append((moment, None, INCIDENT_CATEGORIES))

    openings = [opening for opening in openings if opening[0] < SNAPSHOT - timedelta(hours=1)]
    openings.sort(key=lambda opening: opening[0])
    return openings, heavy_customers


def usable_services(customer, on_day=None):
    """BR-07: services the customer can claim about (not CANCELLED, already started)."""
    return [s for s in customer.services
            if s.status != "CANCELLED" and (on_day is None or s.start_date <= on_day)]


# --- step 3: life cycle of one claim ----------------------------------------------

def simulate_life_cycle(created_at, department, priority):
    """Status changes of a claim, following the state diagram in SRS 2.3."""
    overloaded = department == "TECH" and created_at >= INCIDENT_START
    events = [Event("OPEN", created_at, "CUSTOMER")]
    moment = created_at

    if rng.random() < REJECTION_CHANCE:
        moment += hours(rng.uniform(1, 24))
        events.append(Event("REJECTED", moment, "SUPERVISOR", rng.choice(REJECTION_NOTES)))
        return events

    wait = rng.uniform(*WAIT_FOR_ASSIGNMENT[department])
    if rng.random() < BACKLOG_CHANCE:
        wait *= rng.uniform(*BACKLOG_FACTOR)
    if overloaded:
        wait *= rng.uniform(*INCIDENT_ASSIGNMENT_DELAY)
    moment += hours(wait)
    events.append(Event("ASSIGNED", moment, "SUPERVISOR"))
    moment += hours(rng.uniform(0.5, 6))
    events.append(Event("IN_PROGRESS", moment, "AGENT"))

    reopened = False
    while True:
        work_hours = rng.uniform(*WORK_TIME[department]) * PRIORITY_SPEED[priority]
        if rng.random() < STALLED_CHANCE[department]:
            work_hours *= rng.uniform(*STALLED_FACTOR)
        if overloaded:
            work_hours *= rng.uniform(*INCIDENT_SLOWDOWN)
        work = hours(work_hours)
        if rng.random() < PENDING_CUSTOMER_CHANCE[department]:
            moment += work / 2
            events.append(Event("PENDING_CUSTOMER", moment, "AGENT", "More information requested from the customer."))
            moment += hours(rng.uniform(4, 48))
            events.append(Event("IN_PROGRESS", moment, "CUSTOMER", "The customer sent the requested information."))
            moment += work / 2
        else:
            moment += work
        events.append(Event("RESOLVED", moment, "AGENT", rng.choice(RESOLUTION_NOTES[department])))

        if not reopened and rng.random() < REOPEN_CHANCE:
            reopened = True
            moment += hours(rng.uniform(2, 24))
            events.append(Event("IN_PROGRESS", moment, "CUSTOMER", "The customer reports the problem is not solved."))
            continue
        break

    if rng.random() < 0.7:
        moment += hours(rng.uniform(1, 48))
        events.append(Event("CLOSED", moment, "CUSTOMER", "Solution confirmed by the customer."))
    else:
        moment += AUTO_CLOSE_AFTER
        events.append(Event("CLOSED", moment, "SYSTEM", "Closed automatically after 72 h without reply."))
    return events


def open_claims_for(claims, customer, service, category, moment):
    """BR-03: claims of this customer, service and category still open at `moment`."""
    return [c for c in claims
            if c.customer is customer and c.service is service and c.category == category
            and (c.finished_at is None or c.finished_at > moment)]


def pick_service_and_category(claims, customer, moment, allowed_categories=None):
    """A (service, category) pair that respects BR-07 and BR-03, or None."""
    for _ in range(20):
        services = usable_services(customer, moment.date())
        if not services:
            return None
        service = rng.choice(services)
        codes = [code for code, (_, _, types, _) in CATEGORIES.items()
                 if service.service_type in types and (allowed_categories is None or code in allowed_categories)]
        if not codes:
            continue
        weights = [CATEGORIES[code][3] for code in codes]
        category = rng.choices(codes, weights=weights)[0]
        if len(open_claims_for(claims, customer, service, category, moment)) < 3:
            return service, category
    return None


def pick_agent(employees, claim):
    """BR-02: an agent of the category's department.

    The inactive agent is only a candidate for claims finished before he left,
    so no open claim is assigned to someone who no longer works there.
    """
    finished_at = claim.finished_at
    candidates = [e for e in employees
                  if e.role == "AGENT" and e.department == claim.department
                  and (e.active or (finished_at is not None and finished_at < INACTIVE_SINCE))]
    return rng.choices(candidates, weights=[e.weight for e in candidates])[0]


def add_comments(claim):
    """A few comments, always before the claim is finished and before SNAPSHOT."""
    limit = min(claim.finished_at or SNAPSHOT, SNAPSHOT)
    customer_name = claim.customer.full_name

    for previous, following in zip(claim.events, claim.events[1:] + [None]):
        if previous.status == "PENDING_CUSTOMER":
            claim.comments.append(Comment("EMPLOYEE", claim.agent.full_name,
                                          "Could you send us a photo of the equipment or a copy of the invoice?",
                                          previous.at + timedelta(minutes=1)))
            if following is not None:
                claim.comments.append(Comment("CUSTOMER", customer_name, "Here is the information you asked for.",
                                              following.at - timedelta(minutes=1)))

    if rng.random() < 0.25:
        moment = claim.created_at + hours(rng.uniform(1, 6))
        if moment < limit:
            claim.comments.append(Comment("CUSTOMER", customer_name, "Is there any news about my claim?", moment))

    claim.comments = [c for c in claim.comments if claim.created_at < c.created_at < limit]
    claim.comments.sort(key=lambda c: c.created_at)


def pick_rating(claim):
    """Customers rate only some CLOSED claims; late or slow claims get lower ratings."""
    if claim.events[-1].status != "CLOSED" or rng.random() < 0.25:
        return None
    resolved_at = max(e.at for e in claim.events if e.status == "RESOLVED")
    good = {"SALES": [1, 1, 2, 4, 6], "BILLING": [1, 2, 3, 5, 4], "TECH": [2, 3, 4, 4, 2]}[claim.department]
    if resolved_at > claim.sla_due_at:
        good = [weight * factor for weight, factor in zip(good, [3, 3, 2, 1, 0.5])]
    return rng.choices([1, 2, 3, 4, 5], weights=good)[0]


def create_claims(customers, employees):
    openings, heavy_customers = create_opening_times(customers)
    regular_customers = [c for c in customers if c not in heavy_customers]
    claims = []

    for created_at, customer, allowed_categories in openings:
        choice = None
        if customer is not None:
            choice = pick_service_and_category(claims, customer, created_at)
        while choice is None:
            customer = rng.choice(regular_customers)
            choice = pick_service_and_category(claims, customer, created_at, allowed_categories)
        service, category = choice

        priority = CATEGORIES[category][1]
        if rng.random() < PRIORITY_OVERRIDE_CHANCE:  # a supervisor raised the priority (BR-05)
            priority = PRIORITIES[min(PRIORITIES.index(priority) + 1, len(PRIORITIES) - 1)]

        number = len(claims) + 1
        events = simulate_life_cycle(created_at, CATEGORIES[category][0], priority)
        events = [e for e in events if e.at <= SNAPSHOT]  # step 4: cut at SNAPSHOT
        claim = Claim(number, f"CLM-2026-{number:06d}", customer, service, category, priority,
                      created_at, add_business_hours(created_at, SLA_HOURS[priority]), events)
        if any(e.status == "ASSIGNED" for e in events):
            claim.agent = pick_agent(employees, claim)
        claim.rating = pick_rating(claim)
        add_comments(claim)
        claims.append(claim)
    return claims


# --- step 5: SQL output ------------------------------------------------------------

def sql(value):
    """A Python value as a SQL literal."""
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, datetime):
        return "'" + value.strftime("%Y-%m-%d %H:%M:%S%z")[:-2] + "'"  # e.g. '2026-06-03 14:25:00-03'
    if isinstance(value, date):
        return "'" + value.isoformat() + "'"
    return "'" + str(value).replace("'", "''") + "'"


def values(rows):
    return ",\n".join("    (" + ", ".join(sql(v) for v in row) + ")" for row in rows)


def actor_name(claim, event, supervisors):
    return {"CUSTOMER": claim.customer.email,
            "SUPERVISOR": supervisors[claim.department].email,
            "AGENT": claim.agent.email if claim.agent else None,
            "SYSTEM": "system"}[event.actor]


def write_sql(customers, employees, claims):
    services = [s for c in customers for s in c.services]
    supervisors = {e.department: e for e in employees if e.role == "SUPERVISOR"}

    history_rows = []
    for claim in claims:
        for event, following in zip(claim.events, claim.events[1:] + [None]):
            ended_at = following.at if following else None  # BR-06: next period starts when this one ends
            history_rows.append((claim.id, event.status, event.at, ended_at,
                                 actor_name(claim, event, supervisors), event.note))
    comment_rows = [(claim.id, c.author_type, c.author_name, c.body, c.created_at)
                    for claim in claims for c in claim.comments]
    claim_rows = []
    for c in claims:
        description = f"{CATEGORY_DESCRIPTIONS[c.category]} ({c.service.service_type.lower()} {c.service.number})."
        agent_id = c.agent.id if c.agent else None
        claim_rows.append((c.id, c.claim_number, c.customer.id, c.service.id, c.category, agent_id,
                           description, c.priority, c.sla_due_at, c.rating))

    text = f"""-- =============================================================================
-- DEMO DATA - loaded only with the "dev" Spring profile (spring.flyway.locations
-- includes classpath:db/seed). Never loaded in production.
--
-- GENERATED FILE - do not edit by hand. Change database/seed/generate_demo_data.py
-- and run:  python database/seed/generate_demo_data.py
--
-- Repeatable migration (R__): Flyway runs it after all versioned migrations and
-- again whenever this file changes, so it first empties the demo tables.
-- Snapshot: the data describes the company as of {SNAPSHOT:%Y-%m-%d %H:%M} (UTC-3).
-- =============================================================================

TRUNCATE claim_comment, claim_status_history, claim, employee, customer_service, customer
    RESTART IDENTITY;

INSERT INTO customer (id, document_number, full_name, email, phone, created_at) VALUES
{values((c.id, c.document_number, c.full_name, c.email, c.phone, c.created_at) for c in customers)};

INSERT INTO customer_service (id, customer_id, service_type_id, line_or_account_number, status, start_date)
SELECT v.id, v.customer_id, st.id, v.number, v.status, v.start_date::date
FROM (VALUES
{values((s.id, s.customer_id, s.service_type, s.number, s.status, s.start_date) for s in services)}
) AS v (id, customer_id, service_type, number, status, start_date)
JOIN service_type st ON st.name = v.service_type;

INSERT INTO employee (id, full_name, email, role, department_id, active)
SELECT v.id, v.full_name, v.email, v.role, d.id, v.active
FROM (VALUES
{values((e.id, e.full_name, e.email, e.role, e.department, e.active) for e in employees)}
) AS v (id, full_name, email, role, department_code, active)
JOIN department d ON d.code = v.department_code;

INSERT INTO claim (id, claim_number, customer_id, customer_service_id, category_id,
                   assigned_employee_id, description, priority, sla_due_at, rating)
SELECT v.id, v.claim_number, v.customer_id, v.customer_service_id, cc.id,
       v.assigned_employee_id, v.description, v.priority, v.sla_due_at::timestamptz, v.rating
FROM (VALUES
{values(claim_rows)}
) AS v (id, claim_number, customer_id, customer_service_id, category_code,
        assigned_employee_id, description, priority, sla_due_at, rating)
JOIN claim_category cc ON cc.code = v.category_code;

INSERT INTO claim_status_history (claim_id, status_id, started_at, ended_at, changed_by, note)
SELECT v.claim_id, s.id, v.started_at::timestamptz, v.ended_at::timestamptz, v.changed_by, v.note
FROM (VALUES
{values(history_rows)}
) AS v (claim_id, status_code, started_at, ended_at, changed_by, note)
JOIN status s ON s.code = v.status_code;

INSERT INTO claim_comment (claim_id, author_type, author_name, body, created_at) VALUES
{values(comment_rows)};

-- The rows above use explicit ids, so move each identity sequence past them;
-- otherwise the next row created through the API would reuse id 1.
SELECT setval(pg_get_serial_sequence('customer', 'id'), (SELECT max(id) FROM customer));
SELECT setval(pg_get_serial_sequence('customer_service', 'id'), (SELECT max(id) FROM customer_service));
SELECT setval(pg_get_serial_sequence('employee', 'id'), (SELECT max(id) FROM employee));
SELECT setval(pg_get_serial_sequence('claim', 'id'), (SELECT max(id) FROM claim));
"""
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    # newline="\n": the same file on Windows and Linux, so regenerating it shows no git diff.
    with open(OUTPUT_FILE, "w", encoding="utf-8", newline="\n") as output:
        output.write(text)


CATEGORY_DESCRIPTIONS = {
    "SERVICE_OUTAGE": "The service stopped working completely",
    "NO_SIGNAL": "There is no signal at home",
    "EQUIPMENT_FAILURE": "The equipment provided by the company is not working",
    "SLOW_INTERNET": "The connection is much slower than the contracted speed",
    "INSTALLATION_ISSUE": "The installation was not completed correctly",
    "BILLING_ERROR": "The invoice shows an amount that does not match my plan",
    "DUPLICATE_CHARGE": "I was charged twice for the same month",
    "REFUND_REQUEST": "I request a refund for days without service",
    "PLAN_CHANGE": "I want to change my plan",
    "CANCELLATION_REQUEST": "I want to cancel this service",
}


def main():
    customers = create_customers()
    employees = create_employees()
    claims = create_claims(customers, employees)
    write_sql(customers, employees, claims)

    statuses = {}
    for claim in claims:
        statuses[claim.events[-1].status] = statuses.get(claim.events[-1].status, 0) + 1
    print(f"Wrote {OUTPUT_FILE}: {len(customers)} customers, {len(employees)} employees, "
          f"{len(claims)} claims {statuses}")


if __name__ == "__main__":
    main()
