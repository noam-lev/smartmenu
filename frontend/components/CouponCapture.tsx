"use client";

import { useEffect } from "react";
import { captureCoupon } from "@/lib/coupon";

/** Keeps a ?code= coupon from any page the visitor lands on. Renders nothing. */
export default function CouponCapture() {
  useEffect(() => {
    // Sign-in links also carry ?code=, so those paths are left alone.
    if (!window.location.pathname.startsWith("/auth")) captureCoupon(window.location.search);
  }, []);
  return null;
}
