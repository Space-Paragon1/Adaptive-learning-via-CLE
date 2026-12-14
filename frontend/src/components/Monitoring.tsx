"use client";

import { useEffect } from "react";
import { initMonitoring } from "../lib/monitoring";

/** Starts error reporting once on the client (a no-op without a DSN). */
export default function Monitoring() {
  useEffect(() => {
    initMonitoring();
  }, []);
  return null;
}
