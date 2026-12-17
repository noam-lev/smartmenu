import type { TranslationsMap } from "./menu";

export type OwnerMenu = {
  id: string;
  name: string;
  slug: string;
  kind: "rotation" | "parallel";
  is_default: boolean;
  is_active: boolean;
  translations?: TranslationsMap;
};

export type OwnerRestaurant = {
  id: string;
  name: string;
  slug: string;
  role: string;
  /** The plan includes several menus (enterprise). */
  multi_menu?: boolean;
  max_menus?: number;
  menus: OwnerMenu[];
};
