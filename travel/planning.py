from math import ceil
from .schemas import Trip, Plan, Validation, BudgetItem
from .data import attractions, hotels, transport

FOOD_PER_DAY = 250
RESERVE_PER_DAY = 50

def minimum_required_budget(trip: Trip) -> int:
    food = FOOD_PER_DAY * trip.days * trip.travelers

    reserve = (
        RESERVE_PER_DAY * trip.days * trip.travelers
    )

    accommodation = 0

    if trip.days > 1:
        accommodation = min(
            hotel.nightly
            * ceil(trip.travelers / hotel.capacity)
            * (trip.days - 1)
            for hotel in hotels(trip.destination)
        )

    return food + reserve + accommodation

def minutes(hhmm):
    h,m=map(int,hhmm.split(":"))
    return h*60+m

def validate(trip:Trip, plan:Plan, seen_sources:set[str], seen_attractions:set[str]|None=None, seen_hotels:set[str]|None=None) -> Validation:
    issues=[]; warnings=[]; activity=0; transit=0; accommodation=0
    places={a.id:a for a in attractions(trip.destination)}
    stays={h.id:h for h in hotels(trip.destination)}
    hotel=stays.get(plan.hotel_id or "")
    if trip.days>1 and not hotel: issues.append("A valid destination hotel is required for overnight trips.")
    if plan.hotel_id and not hotel: issues.append("Unknown hotel ID.")
    if hotel and seen_hotels is not None and hotel.id not in seen_hotels: issues.append("Hotel must be found by search_hotels first.")
    if hotel: accommodation=hotel.nightly*ceil(trip.travelers/hotel.capacity)*(trip.days-1)
    if len(plan.days)!=trip.days or sorted(d.day for d in plan.days)!=list(range(1,trip.days+1)):
        issues.append("Days must be exactly 1 through the requested duration.")
    if not plan.source_ids or not set(plan.source_ids).issubset(seen_sources):
        issues.append("Use exact source IDs obtained from retrieval for this destination.")
    used=set(); tags=set()
    max_visits={"relaxed":2,"balanced":3,"packed":5}[trip.pace]
    base_zone=hotel.zone if hotel else ("center" if trip.destination=="Cairo" else "east")
    for day in plan.days:
        if len(day.visits)>max_visits: issues.append(f"Day {day.day}: too many visits for {trip.pace} pace.")
        previous_end=8*60; previous_zone=base_zone
        lunch_gap=False
        for visit in day.visits:
            a=places.get(visit.attraction_id)
            if not a:
                issues.append(f"Unknown attraction {visit.attraction_id}."); continue
            if seen_attractions is not None and a.id not in seen_attractions: issues.append(f"Search for {a.id} first.")
            if a.id in used: issues.append(f"Repeated attraction: {a.name}.")
            used.add(a.id); tags.update(a.tags)
            start=minutes(visit.start); end=start+a.duration
            leg=transport(previous_zone,a.zone)
            transit+=leg.cost_per_person*trip.travelers
            if start<previous_end+leg.minutes: issues.append(f"Day {day.day}: overlap or insufficient travel before {a.name}.")
            if start<a.opens*60 or end>a.closes*60: issues.append(f"Day {day.day}: {a.name} outside fixture opening hours.")
            if end>20*60: issues.append(f"Day {day.day}: activity ends after 20:00.")
            free_start=previous_end+leg.minutes
            if min(start,15*60)-max(free_start,12*60)>=30: lunch_gap=True
            previous_end=end; previous_zone=a.zone
            activity+=a.ticket*trip.travelers
        leg=transport(previous_zone,base_zone)
        transit+=leg.cost_per_person*trip.travelers
        if previous_end+leg.minutes>21*60: issues.append(f"Day {day.day}: return after 21:00.")
        if min(15*60,21*60)-max(12*60,previous_end+leg.minutes)>=30: lunch_gap=True
        if not lunch_gap: issues.append(f"Day {day.day}: reserve at least 30 minutes for lunch between 12:00 and 15:00.")
    interests={i.strip().lower() for i in trip.interests}
    missing=interests-tags
    if missing: warnings.append("No exact matching activity tag for: "+", ".join(sorted(missing)))
    if interests and not (interests & tags): issues.append("No activities match any requested interest tag; clarify or revise.")
    food=FOOD_PER_DAY*trip.days*trip.travelers
    reserve=RESERVE_PER_DAY*trip.days*trip.travelers
    total=accommodation+food+reserve+activity+transit
    budget=BudgetItem(accommodation=accommodation,food=food,transport=transit,activities=activity,reserve=reserve,total=total,remaining=trip.budget-total)
    if total>trip.budget: issues.append(f"Budget exceeded by {total-trip.budget} EGP.")
    return Validation(valid=not issues, issues=issues, warnings=warnings,budget=budget)

def test_minimum_required_budget():
    from travel.planning import minimum_required_budget

    trip = Trip(
        destination="Cairo",
        budget=500,
        days=3,
        travelers=1,
        interests=["history"]
    )

    minimum = minimum_required_budget(trip)

    assert minimum == 2200
    assert trip.budget < minimum