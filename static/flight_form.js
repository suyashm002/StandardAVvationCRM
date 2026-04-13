/**
 * Flight form auto-calculations and auto-fill.
 * Reduces admin manual entry by ~60%.
 */
document.addEventListener("DOMContentLoaded", function () {
  // ── Auto-calculate Total Time from Hobbs or Block Times ──────────
  const hobbsStart = document.getElementById("hobbs_start");
  const hobbsEnd = document.getElementById("hobbs_end");
  const depTime = document.getElementById("departure_time");
  const arrTime = document.getElementById("arrival_time");
  const totalTime = document.getElementById("total_time");
  const onDuty = document.getElementById("on_duty");
  const offDuty = document.getElementById("off_duty");
  const dutyHours = document.getElementById("duty_hours");

  function parseTime(str) {
    if (!str) return null;
    const parts = str.split(":");
    if (parts.length !== 2) return null;
    return parseInt(parts[0]) + parseInt(parts[1]) / 60;
  }

  function calcHobbs() {
    const s = parseFloat(hobbsStart?.value);
    const e = parseFloat(hobbsEnd?.value);
    if (!isNaN(s) && !isNaN(e) && e > s) {
      totalTime.value = (e - s).toFixed(1);
      autoFillFromTotal();
    }
  }

  function calcBlock() {
    const d = parseTime(depTime?.value);
    const a = parseTime(arrTime?.value);
    if (d !== null && a !== null && a > d && !totalTime.value) {
      totalTime.value = (a - d).toFixed(1);
      autoFillFromTotal();
    }
  }

  function calcDuty() {
    const on = parseTime(onDuty?.value);
    const off = parseTime(offDuty?.value);
    if (on !== null && off !== null && off > on) {
      dutyHours.value = (off - on).toFixed(1);
    }
  }

  hobbsStart?.addEventListener("change", calcHobbs);
  hobbsEnd?.addEventListener("change", calcHobbs);
  depTime?.addEventListener("change", calcBlock);
  arrTime?.addEventListener("change", calcBlock);
  onDuty?.addEventListener("change", calcDuty);
  offDuty?.addEventListener("change", calcDuty);

  // ── Auto-fill time categories from Total Time ────────────────────
  const dualReceived = document.getElementById("dual_received");
  const dualGiven = document.getElementById("dual_given");
  const picTime = document.getElementById("pic_time");
  const soloTime = document.getElementById("solo_time");
  const instructorSelect = document.getElementById("instructor_id");

  function autoFillFromTotal() {
    const tt = parseFloat(totalTime?.value);
    if (isNaN(tt) || tt <= 0) return;

    // If instructor is selected → assume dual received
    if (instructorSelect && parseInt(instructorSelect.value) > 0) {
      if (!dualReceived.value || dualReceived.value === "0")
        dualReceived.value = tt.toFixed(1);
    }
    // If no instructor → assume solo
    if (
      instructorSelect &&
      parseInt(instructorSelect.value) === 0 &&
      soloTime
    ) {
      if (!soloTime.value || soloTime.value === "0")
        soloTime.value = tt.toFixed(1);
      if (!picTime.value || picTime.value === "0")
        picTime.value = tt.toFixed(1);
    }
  }

  totalTime?.addEventListener("change", autoFillFromTotal);
  instructorSelect?.addEventListener("change", function () {
    // Clear previous auto-fill and re-calculate
    if (dualReceived) dualReceived.value = "";
    if (soloTime) soloTime.value = "";
    if (picTime) picTime.value = "";
    autoFillFromTotal();
  });

  // ── Auto-sum All Landings ────────────────────────────────────────
  const dayLdg = document.getElementById("day_landings");
  const nightLdg = document.getElementById("night_landings");
  const tg = document.getElementById("touch_and_go");
  const allLdg = document.getElementById("all_landings");

  function sumLandings() {
    const d = parseInt(dayLdg?.value) || 0;
    const n = parseInt(nightLdg?.value) || 0;
    const t = parseInt(tg?.value) || 0;
    if (allLdg) allLdg.value = d + n + t;
  }

  dayLdg?.addEventListener("change", sumLandings);
  nightLdg?.addEventListener("change", sumLandings);
  tg?.addEventListener("change", sumLandings);

  // ── Aircraft defaults auto-fill ──────────────────────────────────
  const aircraftSelect = document.getElementById("aircraft_id");
  aircraftSelect?.addEventListener("change", function () {
    const aid = this.value;
    if (!aid) return;
    fetch("/api/aircraft_defaults/" + aid)
      .then((r) => r.json())
      .then((data) => {
        if (data.rental_rate_wet) {
          // Show estimated cost if we have total_time
          updateCostEstimate();
        }
      })
      .catch(() => {});
  });

  // ── Billing estimate ─────────────────────────────────────────────
  const costDisplay = document.getElementById("cost_estimate");

  function updateCostEstimate() {
    const tt = parseFloat(totalTime?.value) || 0;
    const aid = aircraftSelect?.value;
    const iid = instructorSelect?.value;
    if (tt <= 0 || !aid) return;

    fetch(`/api/cost_estimate?aircraft_id=${aid}&instructor_id=${iid || 0}&total_time=${tt}`)
      .then((r) => r.json())
      .then((data) => {
        if (costDisplay) {
          costDisplay.textContent =
            `Aircraft: $${data.aircraft_cost.toFixed(0)} + ` +
            `Instructor: $${data.instructor_cost.toFixed(0)} = ` +
            `Total: $${data.total_cost.toFixed(0)}`;
          costDisplay.style.display = "block";
        }
      })
      .catch(() => {});
  }

  totalTime?.addEventListener("change", updateCostEstimate);
  aircraftSelect?.addEventListener("change", updateCostEstimate);
  instructorSelect?.addEventListener("change", updateCostEstimate);

  // ── Set today's date as default ──────────────────────────────────
  const flightDate = document.getElementById("flight_date");
  if (flightDate && !flightDate.value) {
    flightDate.value = new Date().toISOString().split("T")[0];
  }
});
