"""Fetch recent Garmin workouts (no GPS coordinates) to data/garmin_workouts.json."""
import json
import os
import re
from datetime import date, datetime, timedelta, timezone

from garminconnect import Garmin

OUTPUT = "data/garmin_workouts.json"
LOOKBACK_DAYS = 90

_GPS_KEY = re.compile(
    r"(latitude|longitude|coordinate|polyline|gps|location|lng|"
    r"(^|_)lat($|_)|(^|_)lon($|_)|startlat|startlon|endlat|endlon)",
    re.IGNORECASE,
)


def strip_gps(value):
    """Recursively remove GPS / latitude / longitude / location fields."""
    if isinstance(value, dict):
        return {
            k: strip_gps(v)
            for k, v in value.items()
            if not _GPS_KEY.search(str(k))
        }
    if isinstance(value, list):
        return [strip_gps(v) for v in value]
    return value


def clean_details(details):
    """Strip GPS from activity details, including metric stream columns.

    activityDetailMetrics rows are plain arrays whose columns are described
    by metricDescriptors, so GPS columns must be removed from both.
    """
    if not isinstance(details, dict):
        return strip_gps(details)
    details = dict(details)
    descriptors = details.get("metricDescriptors") or []
    drop_indexes = {
        d.get("metricsIndex")
        for d in descriptors
        if isinstance(d, dict) and _GPS_KEY.search(str(d.get("key", "")))
    }
    if drop_indexes:
        kept = [d for d in descriptors if d.get("metricsIndex") not in drop_indexes]
        remap = {old.get("metricsIndex"): i for i, old in enumerate(kept)}
        for d in kept:
            d = dict(d)
        details["metricDescriptors"] = [
            {**d, "metricsIndex": remap[d.get("metricsIndex")]}
            for d in kept
            if isinstance(d, dict)
        ]
        rows = details.get("activityDetailMetrics") or []
        cleaned_rows = []
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get("metrics"), list):
                row = {
                    **row,
                    "metrics": [
                        v for i, v in enumerate(row["metrics"]) if i not in drop_indexes
                    ],
                }
            cleaned_rows.append(row)
        details["activityDetailMetrics"] = cleaned_rows
    return strip_gps(details)


def main():
    email = os.environ["GARMIN_EMAIL"]
    password = os.environ["GARMIN_PASSWORD"]
    client = Garmin(email, password)
    client.login()
    print("Garmin login OK")

    end = date.today()
    start = end - timedelta(days=LOOKBACK_DAYS)
    activities = client.get_activities_by_date(start.isoformat(), end.isoformat())
    print(f"Activities {start} to {end}: {len(activities)}")

    workouts = []
    for activity in activities:
        activity_id = activity.get("activityId")
        entry = {"summary": strip_gps(activity)}
        if activity_id is not None:
            try:
                entry["details"] = clean_details(
                    client.get_activity_details(activity_id)
                )
            except Exception as exc:
                print(f"details failed for {activity_id}: {exc}")
            try:
                entry["splits"] = strip_gps(client.get_activity_splits(activity_id))
            except Exception as exc:
                print(f"splits failed for {activity_id}: {exc}")
        workouts.append(entry)

    workouts.sort(
        key=lambda w: w["summary"].get("startTimeLocal", ""), reverse=True
    )
    payload = {
        "updated": datetime.now(timezone.utc).isoformat(),
        "count": len(workouts),
        "activities": workouts,
    }
    os.makedirs("data", exist_ok=True)
    with open(OUTPUT, "w") as f:
        json.dump(payload, f, indent=2)
    print(f"Wrote {OUTPUT}: {len(workouts)} activities")
    if workouts:
        latest = workouts[0]["summary"]
        print(
            "Latest:",
            latest.get("startTimeLocal"),
            latest.get("activityName"),
            (latest.get("activityType") or {}).get("typeKey"),
        )


if __name__ == "__main__":
    main()
