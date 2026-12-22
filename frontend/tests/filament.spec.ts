import { type Page, expect, test } from "@playwright/test"
import type { FilamentPublic } from "../src/client"

test.use({ storageState: { cookies: [], origins: [] } })

const productUrl = "https://eu.store.bambulab.com/de/products/petg-basic"
const filament: FilamentPublic = {
  id: "00000000-0000-4000-8000-000000000001",
  colour: "Weiß",
  colour_hex: "#FFFFFF",
  material: "PETG",
  manufacturer: "Bambu Lab",
  product_name: "PETG Basic",
  supplier_colour_code: "30106",
  supplier_checked_at: "2026-11-17T19:00:00Z",
  supplier_variants: {
    spool: {
      sku: "703100873995440158",
      name: "Filament mit Spule / 1 kg",
      price: 18.99,
      availability: "OutOfStock",
      purchase_url: `${productUrl}?id=703100873995440158`,
    },
    refill: {
      sku: "703100873995440152",
      name: "Nachfüllpackung / 1 kg",
      price: 15.99,
      availability: "InStock",
      purchase_url: `${productUrl}?id=703100873995440152`,
    },
  },
  supplier_data: {
    variants: {
      spool: {
        sku: "703100873995440158",
        offers: {
          priceCurrency: "EUR",
          availability: "https://schema.org/OutOfStock",
        },
      },
    },
  },
  price: 18.99,
  spools: 0,
  refills: 0,
  purchase_url: `${productUrl}?id=703100873995440158`,
  created_at: "2026-11-17T19:00:00Z",
}

async function mockAdmin(page: Page) {
  await page.addInitScript(() =>
    localStorage.setItem("access_token", "test-token"),
  )
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname
    if (path === "/api/v1/users/me") {
      return route.fulfill({
        json: {
          id: "00000000-0000-4000-8000-000000000002",
          email: "admin@example.com",
          permissions: "superuser",
          is_active: true,
        },
      })
    }
    if (path === "/api/v1/navigation/") return route.fulfill({ json: [] })
    return route.fulfill({ json: { data: [], count: 0 } })
  })
}

test("admin imports one row per colour and manages spool and refill stock", async ({
  page,
}) => {
  await mockAdmin(page)
  let entries: FilamentPublic[] = []
  await page.route("**/api/v1/filaments/", (route) =>
    route.fulfill({ json: { data: entries, count: entries.length } }),
  )
  await page.route("**/api/v1/filaments/import-bambu-eu", (route) => {
    expect(route.request().method()).toBe("POST")
    entries = [
      {
        ...filament,
        spools: entries[0]?.spools ?? 0,
        refills: entries[0]?.refills ?? 0,
      },
    ]
    return route.fulfill({
      json: {
        imported: 1,
        checked_at: filament.supplier_checked_at,
        hex_updated: 1,
        hex_error: null,
      },
    })
  })
  await page.route(`**/api/v1/filaments/${filament.id}/stock`, (route) => {
    expect(route.request().method()).toBe("POST")
    const { delta, variant } = route.request().postDataJSON()
    const field = variant === "refill" ? "refills" : "spools"
    entries = [
      { ...entries[0], [field]: Math.max(0, (entries[0][field] ?? 0) + delta) },
    ]
    return route.fulfill({ json: entries[0] })
  })

  await page.goto("/suadmin")
  await page.getByRole("button", { name: "Import / refresh Bambu EU" }).click()
  await expect(
    page.getByText("1 PETG Basic colours saved.", { exact: false }),
  ).toBeVisible()
  await expect(
    page.getByText("1 hex codes updated from Bambu.", { exact: false }),
  ).toBeVisible()
  await page.getByRole("link", { name: "Manage Filament" }).click()
  const rows = page.getByRole("row").filter({ hasText: "Weiß" })
  await expect(rows).toHaveCount(1)
  const row = rows.first()
  await expect(row.getByText("Bambu colour 30106")).toBeVisible()
  await expect(row.getByText("Out of stock", { exact: true })).toBeVisible()
  await expect(row.getByText("In stock", { exact: true })).toBeVisible()
  await expect(row.getByText("With spool €18.99")).toBeVisible()
  await expect(row.getByText("Refill €15.99")).toBeVisible()
  await expect(
    row.getByRole("link", { name: "Buy refill from EU" }),
  ).toHaveAttribute("href", filament.supplier_variants!.refill!.purchase_url)
  const spoolStock = row.getByRole("group", { name: "With spool stock" })
  const refillStock = row.getByRole("group", { name: "Refill stock" })
  await spoolStock.getByRole("button", { name: /Add 1 of/ }).click()
  await expect(spoolStock.getByText("1 spools at UBDM")).toBeVisible()
  await refillStock.getByRole("button", { name: /Add half of/ }).click()
  await expect(refillStock.getByText("0.5 refills at UBDM")).toBeVisible()
  await expect(spoolStock.getByText("1 spools at UBDM")).toBeVisible()
  await page.getByRole("button", { name: "Import / refresh Bambu EU" }).click()
  await expect(spoolStock.getByText("1 spools at UBDM")).toBeVisible()
  await expect(refillStock.getByText("0.5 refills at UBDM")).toBeVisible()
  await row.getByRole("button", { name: "Details", exact: true }).click()
  const details = page.getByRole("dialog")
  await expect(
    details.getByText(/With spool .*EU variant ID 703100873995440158/),
  ).toBeVisible()
  await expect(details.locator("pre")).toContainText('"priceCurrency": "EUR"')
  await details.getByRole("button", { name: "Close" }).click()
  await page
    .getByRole("combobox", { name: "Filter stock" })
    .selectOption("local")
  await expect(row).toBeVisible()
  await spoolStock.getByRole("button", { name: /Use half of/ }).click()
  await spoolStock.getByRole("button", { name: /Use half of/ }).click()
  await expect(row).toBeVisible()
  await refillStock.getByRole("button", { name: /Use half of/ }).click()
  await expect(
    page.getByText("No filament matches these filters."),
  ).toBeVisible()
})

test("hex table failure is reported without losing the stock refresh", async ({
  page,
}) => {
  await mockAdmin(page)
  await page.route("**/api/v1/filaments/", (route) =>
    route.fulfill({ json: { data: [filament], count: 1 } }),
  )
  await page.route("**/api/v1/filaments/import-bambu-eu", (route) =>
    route.fulfill({
      json: {
        imported: 17,
        checked_at: filament.supplier_checked_at,
        hex_updated: 0,
        hex_error:
          "Bambu's hex code table could not be read; existing hex codes were kept.",
      },
    }),
  )
  await page.goto("/filament")
  await page.getByRole("button", { name: "Import / refresh Bambu EU" }).click()
  await expect(
    page.getByText(/17 PETG Basic colours saved.*existing hex codes were kept/),
  ).toBeVisible()
})

test("failed refresh keeps the existing stock visible", async ({ page }) => {
  await mockAdmin(page)
  await page.route("**/api/v1/filaments/", (route) =>
    route.fulfill({ json: { data: [{ ...filament, spools: 2 }], count: 1 } }),
  )
  await page.route("**/api/v1/filaments/import-bambu-eu", (route) =>
    route.fulfill({
      status: 502,
      json: { detail: "Could not retrieve valid Bambu Lab EU stock." },
    }),
  )
  await page.goto("/filament")
  await page.getByRole("button", { name: "Import / refresh Bambu EU" }).click()
  await expect(
    page.getByText("Could not retrieve valid Bambu Lab EU stock."),
  ).toBeVisible()
  await expect(page.getByText("2 spools at UBDM")).toBeVisible()
})

test("admin can approve a filament for the stool palette", async ({ page }) => {
  await mockAdmin(page)
  let entry: FilamentPublic = {
    ...filament,
    colour_hex: "#FFFFFF",
    available_for_stools: false,
  }
  await page.route("**/api/v1/filaments/", (route) =>
    route.fulfill({ json: { data: [entry], count: 1 } }),
  )
  await page.route(`**/api/v1/filaments/${filament.id}`, async (route) => {
    expect(route.request().method()).toBe("PATCH")
    const update = route.request().postDataJSON()
    expect(update.available_for_stools).toBe(true)
    expect(update.colour_hex).toBe("#FFFFFF")
    entry = { ...entry, ...update }
    await route.fulfill({ json: entry })
  })
  await page.goto("/filament")
  const row = page.getByRole("row").filter({ hasText: filament.colour })
  await row.getByRole("button", { name: "Edit filament", exact: true }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByText("Available for stools", { exact: true }).click()
  await dialog.getByRole("button", { name: "Save", exact: true }).click()
  await expect(dialog).not.toBeVisible()
  await row.getByRole("button", { name: "Edit filament", exact: true }).click()
  await expect(
    dialog.getByRole("checkbox", { name: "Available for stools" }),
  ).toBeChecked()
})

test("repeated half-spool clicks stay on the same colour and option", async ({
  page,
}) => {
  await mockAdmin(page)
  let entries: FilamentPublic[] = [
    { ...filament, spools: 1, refills: 4 },
    {
      ...filament,
      id: "00000000-0000-4000-8000-000000000003",
      colour: "Schwarz",
      supplier_colour_code: "30105",
      spools: 7,
      refills: 0,
    },
  ]
  const adjustments: { id: string; delta: number; variant: string }[] = []
  await page.route("**/api/v1/filaments/", (route) =>
    route.fulfill({ json: { data: entries, count: entries.length } }),
  )
  await page.route("**/api/v1/filaments/*/stock", (route) => {
    const id = new URL(route.request().url()).pathname.split("/").at(-2)!
    const { delta, variant } = route.request().postDataJSON()
    adjustments.push({ id, delta, variant })
    const field = variant === "refill" ? "refills" : "spools"
    entries = entries.map((entry) =>
      entry.id === id
        ? { ...entry, [field]: (entry[field] ?? 0) + delta }
        : entry,
    )
    return route.fulfill({ json: entries.find((entry) => entry.id === id) })
  })
  await page.goto("/filament")
  const white = page.getByRole("row").filter({ hasText: "Weiß" })
  const spool = white.getByRole("group", { name: "With spool stock" })
  const refill = white.getByRole("group", { name: "Refill stock" })
  const black = page.getByRole("row").filter({ hasText: "Schwarz" })
  const add = spool.getByRole("button", { name: /Add half of/ })
  const subtract = spool.getByRole("button", { name: /Use half of/ })
  await expect(add).toBeEnabled()
  const addBox = (await add.boundingBox())!
  const subtractBox = (await subtract.boundingBox())!

  // Click fixed screen positions, as a person repeatedly adjusting stock does.
  for (const [button, box, quantity] of [
    [add, addBox, 1.5],
    [add, addBox, 2],
    [subtract, subtractBox, 1.5],
    [subtract, subtractBox, 1],
  ] as const) {
    await expect(button).toBeEnabled()
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
    await expect(spool.getByText(`${quantity} spools at UBDM`)).toBeVisible()
    await expect(refill.getByText("4 refills at UBDM")).toBeVisible()
    await expect(black.getByText("7 spools at UBDM")).toBeVisible()
  }
  expect(adjustments).toEqual(
    [0.5, 0.5, -0.5, -0.5].map((delta) => ({
      id: filament.id,
      delta,
      variant: "spool",
    })),
  )
})
