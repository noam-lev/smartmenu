import type { MetadataRoute } from "next";
import { getSiteUrl } from "@/lib/siteUrl";

export default function sitemap(): MetadataRoute.Sitemap {
  const site = getSiteUrl();
  const alternates = { languages: { en: `${site}/en`, he: `${site}/he` } };
  return [
    { url: `${site}/en`, changeFrequency: "weekly", priority: 1, alternates },
    { url: `${site}/he`, changeFrequency: "weekly", priority: 1, alternates },
    { url: `${site}/terms`, changeFrequency: "yearly", priority: 0.3 },
    { url: `${site}/privacy`, changeFrequency: "yearly", priority: 0.3 },
  ];
}
