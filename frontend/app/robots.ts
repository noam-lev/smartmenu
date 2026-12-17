import type { MetadataRoute } from "next";
import { indexingAllowed } from "@/lib/landingSeo";
import { getSiteUrl } from "@/lib/siteUrl";

export default function robots(): MetadataRoute.Robots {
  if (!indexingAllowed()) return { rules: { userAgent: "*", disallow: "/" } };
  return {
    rules: {
      userAgent: "*",
      allow: ["/en", "/he", "/terms", "/privacy"],
      disallow: ["/"],
    },
    sitemap: `${getSiteUrl()}/sitemap.xml`,
  };
}
