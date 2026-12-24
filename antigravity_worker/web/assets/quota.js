"use strict";

function quotaGroup(groups, model) {
  const normalize = (text) => text.toLowerCase().replace(/\s*\((?:low|medium|high|xhigh|max)\)$/, "").trim();
  const name = normalize(model);
  const exact = groups.find((group) => normalize(group.name) === name);
  if (exact) return exact;
  const members = groups.filter((group) => {
    const list = /^Models within this group:\s*(.+)$/im.exec(group.description)?.[1];
    return list?.split(",").some((member) => normalize(member) === name);
  });
  return members.length === 1 ? members[0] : undefined;
}

function isFiveHourBucket(bucket) {
  return bucket.window === "5h" || /five hour|\b5[ -]?hour/i.test(bucket.name);
}

function quotaWindow(bucket) {
  const translate = typeof t === "function" ? t : null;
  if (isFiveHourBucket(bucket)) return translate ? translate("quota.window5h") : "5시간";
  if (bucket.window === "weekly" || /weekly/i.test(bucket.name)) return translate ? translate("quota.window7d") : "7일";
  return bucket.name || (translate ? translate("quota.windowDefault") : "사용 한도");
}
