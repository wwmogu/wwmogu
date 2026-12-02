/* Shared by the deployed game and its local, file:// preview. */
(() => {
  "use strict";
  const DAY = 86400000;
  const source = "https://github.com/users/wwmogu/contributions";
  const publishedData = "https://raw.githubusercontent.com/wwmogu/wwmogu/contribution_game/activity-days.json";

  function dayNumber(stamp) {
    if (typeof stamp !== "string" || !/^\d{4}-\d\d-\d\d$/.test(stamp)) return NaN;
    const t = Date.parse(stamp + "T00:00:00Z");
    return Number.isFinite(t) && new Date(t).toISOString().startsWith(stamp + "T") ? t / DAY : NaN;
  }

  function validate(snapshot) {
    if (!snapshot || snapshot.user !== "wwmogu" || snapshot.source !== source ||
        !Array.isArray(snapshot.days) || typeof snapshot.fetched_at !== "string" ||
        !/^\d{4}-\d{2}-\d{2}T/.test(snapshot.fetched_at) || !Number.isFinite(Date.parse(snapshot.fetched_at))) return null;
    const start = dayNumber(snapshot.from);
    const end = dayNumber(snapshot.through);
    const length = snapshot.days.length;
    if (length < 176 || length > 182 || end - start + 1 !== length ||
        new Date(start * DAY).getUTCDay() !== 0 || end >= Math.floor(Date.now() / DAY)) return null;
    for (let i = 0; i < length; i++) {
      const row = snapshot.days[i];
      if (!row || dayNumber(row.date) !== start + i || !Number.isSafeInteger(row.count) ||
          row.count < 0 || !Number.isInteger(row.level) || row.level < 0 || row.level > 4 ||
          (row.count === 0) !== (row.level === 0)) return null;
    }
    return snapshot;
  }

  async function loadContributionSnapshot() {
    const bundled = validate(window.CONTRIBUTION_SNAPSHOT);
    if (/^https?:$/.test(location.protocol)) {
      const deployed = location.hostname === "wwmogu.github.io";
      const url = deployed ? publishedData : new URL("../assets/activity-days.json", location.href);
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 6000);
      try {
        const response = await fetch(url, {cache: "no-store", signal: controller.signal});
        if (response.ok) {
          const live = validate(await response.json());
          if (live && (!bundled || live.through > bundled.through ||
              (live.through === bundled.through && Date.parse(live.fetched_at) >= Date.parse(bundled.fetched_at)))) {
            return live;
          }
        }
      } catch {
        // Preserve the most recent verified local board when a fetch fails.
      } finally {
        clearTimeout(timeout);
      }
    }
    if (bundled) return bundled;
    throw new Error("The contribution calendar is unavailable.");
  }

  window.validateContributionSnapshot = validate;
  window.loadContributionSnapshot = loadContributionSnapshot;
})();
