import type { FilamentImportRequest } from "./client/types.gen"

export type FilamentProduct = NonNullable<FilamentImportRequest["product"]>

export const PRODUCT_LABELS: Record<FilamentProduct, string> = {
  "petg-basic": "PETG Basic",
  "pla-basic": "PLA Basic",
  "pla-matte": "PLA Matte",
  "pla-translucent": "PLA Translucent",
  "tpu-95a-hf": "TPU 95A HF",
}

export const FILAMENT_PRODUCTS = Object.keys(PRODUCT_LABELS) as FilamentProduct[]
