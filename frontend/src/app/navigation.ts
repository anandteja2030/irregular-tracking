import type { ComponentType, SVGProps } from "react";
import {
  AnomalyIcon,
  EvaluationIcon,
  OverviewIcon,
  SceneIcon,
  SettingsIcon,
  StudioIcon,
  TrackIcon,
} from "../components/icons";

export interface NavItem {
  id: string;
  path: string;
  label: string;
  /** Two-digit index shown in the rail, matching a command surface. */
  index: string;
  shortcut: string;
  blurb: string;
  Icon: ComponentType<SVGProps<SVGSVGElement>>;
  /** Any one of these permissions shows the item; the API still enforces it. */
  permissions?: string[];
}

export const NAV_ITEMS: NavItem[] = [
  {
    id: "overview",
    path: "/",
    label: "Command Overview",
    index: "01",
    shortcut: "O",
    blurb: "Runtime state, storage envelope and the operational surface.",
    Icon: OverviewIcon,
  },
  {
    id: "studio",
    path: "/video-studio",
    label: "Video Studio",
    index: "02",
    shortcut: "V",
    blurb: "Source inventory and the analysis intake surface.",
    Icon: StudioIcon,
  },
  {
    id: "tracks",
    path: "/tracks",
    label: "Track Explorer",
    index: "03",
    shortcut: "T",
    blurb: "Trajectories, observations and per-object telemetry.",
    Icon: TrackIcon,
  },
  {
    id: "anomalies",
    path: "/anomalies",
    label: "Anomaly Center",
    index: "04",
    shortcut: "A",
    blurb: "Fused scoring evidence across rules, model and scene.",
    Icon: AnomalyIcon,
  },
  {
    id: "scene",
    path: "/scene",
    label: "Scene Intelligence",
    index: "05",
    shortcut: "S",
    blurb: "Calibration baseline, zones and movement deviations.",
    Icon: SceneIcon,
  },
  {
    id: "zones",
    path: "/zones",
    label: "Zone Control",
    index: "06",
    shortcut: "Z",
    blurb: "Typed zones, geometry, dwell limits and access policy.",
    Icon: SceneIcon,
  },
  {
    id: "cameras",
    path: "/cameras",
    label: "Camera Management",
    index: "07",
    shortcut: "C",
    blurb: "Camera records, scene binding and measured connection state.",
    Icon: SceneIcon,
  },
  {
    id: "scenes",
    path: "/scenes",
    label: "Scene Profiles",
    index: "08",
    shortcut: "P",
    blurb: "Camera-bound scene configuration and per-camera calibration.",
    Icon: SceneIcon,
  },
  {
    id: "evaluation",
    path: "/evaluation",
    label: "Evaluation & Reports",
    index: "09",
    shortcut: "E",
    blurb: "Ground-truth metrics and exportable session reports.",
    Icon: EvaluationIcon,
  },
  {
    id: "settings",
    path: "/settings",
    label: "System Settings",
    index: "10",
    shortcut: ",",
    blurb: "Engine configuration, thresholds and stored paths.",
    Icon: SettingsIcon,
  },
  {
    id: "status",
    path: "/status",
    label: "System Status",
    index: "12",
    shortcut: "Y",
    blurb: "Backend, database, model, jobs, cameras, storage and errors.",
    Icon: SettingsIcon,
    permissions: ["system:read"],
  },
  {
    id: "access",
    path: "/access",
    label: "Access & Audit",
    index: "11",
    shortcut: "U",
    blurb: "Accounts, roles and the operator audit trail.",
    Icon: SettingsIcon,
    permissions: ["users:manage", "audit:read"],
  },
];

export function navItemForPath(pathname: string): NavItem {
  if (pathname === "/") return NAV_ITEMS[0];
  const match = NAV_ITEMS.find(
    (item) => item.path !== "/" && pathname.startsWith(item.path),
  );
  return match ?? NAV_ITEMS[0];
}
