import { test, expect } from "@playwright/test";

const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGPUiKpgwAaYsIoOWgkAyBQBChyhGDgAAAAASUVORK5CYII=",
  "base64"
);

test("user can create a local image-to-video job and read its logs", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle("Kaggle AI Studio");
  await expect(page.getByRole("heading", { name: /Turn a still into motion/ })).toBeVisible();
  await expect(page.getByText("API connected")).toBeVisible();

  await page.locator("#prompt").fill("Playwright local job smoke test");
  await page.locator("#source-image").setInputFiles({
    name: "source-frame.png",
    mimeType: "image/png",
    buffer: png
  });

  await page.getByRole("button", { name: /Create local job/ }).click();

  await expect(page.getByText(/was saved locally\. No Kaggle run was started/)).toBeVisible();
  const job = page.locator(".job-card").filter({ hasText: "Playwright local job smoke test" });
  await expect(job).toBeVisible();
  await expect(job.locator(".job-status")).toContainText("awaiting approval");
  await expect(job.locator(".job-footnote")).toContainText("No verified MP4 output");

  await job.getByRole("button", { name: "Logs" }).click();
  await expect(job.locator(".job-logs")).toContainText(
    "Kaggle execution is disabled; no remote job was submitted."
  );
});
