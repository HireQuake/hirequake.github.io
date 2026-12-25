// Role names and icons. The role itself is worked out from the job title by
// the server (backend/app/roles.py). Icons are drawn on a 24 x 24 grid and are
// used both in the panels and, painted onto a canvas, on the map.
import { t } from "./i18n.js";

export const ROLES = {
  software: { name: t("Software"), icon: "M8 7l-5 5 5 5M16 7l5 5-5 5" },
  ai: { name: t("AI & research"), icon: "M12 3v18M3 12h18M6 6l12 12M18 6L6 18" },
  data: { name: t("Data"), icon: "M5 20v-7M12 20V4M19 20v-11" },
  infra: { name: t("Cloud & infra"), icon: "M7 18a4 4 0 0 1 0-8 5 5 0 0 1 10 0 4 4 0 0 1 0 8z" },
  security: { name: t("Security"), icon: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6z" },
  product: { name: t("Product & projects"), icon: "M5 21V4h13l-3 4 3 4H5" },
  design: { name: t("Design"), icon: "M4 20l4-1L20 7l-3-3L5 16zM14 7l3 3" },
  qa: { name: t("Testing"), icon: "M4 13l5 5L20 6" },
  hardware: { name: t("Hardware"), icon: "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4" },
  support: { name: t("Support & solutions"), icon: "M4 14v-2a8 8 0 0 1 16 0v2M4 13h3v6H4zM17 13h3v6h-3z" },
  other: { name: t("Other"), icon: "M4 8h16v11H4zM9 8V5h6v3" },
};
export const LAYOFF_ICON = "M12 4v14M6 12l6 6 6-6";

export const LEVELS = {
  intern: t("Intern"), junior: t("Junior"), mid: t("No level stated"), senior: t("Senior"), staff: t("Staff+"), lead: t("Lead & manager"),
};
export const WORKPLACES = { remote: t("Remote"), hybrid: t("Hybrid"), onsite: t("On site") };

export const roleName = (role) => ROLES[role]?.name || t("Other");
export const iconName = ({ kind, role }) => (kind === "layoff" ? "layoff" : ROLES[role] ? role : "other");
export const iconPath = (name) => (name === "layoff" ? LAYOFF_ICON : ROLES[name].icon);
