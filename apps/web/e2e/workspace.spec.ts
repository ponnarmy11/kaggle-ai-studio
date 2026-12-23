import { test, expect } from "@playwright/test";

const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAgAAAAICAIAAABLbSncAAAAFElEQVR4nGPUiKpgwAaYsIoOWgkAyBQBChyhGDgAAAAASUVORK5CYII=",
  "base64"
);

test("user can create a local image-to-video job and read its logs", async ({ page }) => {
  await page.goto("/");

  await expect(page).toHaveTitle("Kaggle AI Studio");
  await expect(page.getByRole("heading", { name: /Turn a still into motion/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Kaggle connection & quota gate" })).toBeVisible();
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
  await expect(job.getByRole("button", { name: /Run on Kaggle/ })).toBeDisabled();

  await job.getByRole("button", { name: "Logs" }).click();
  await expect(job.locator(".job-logs")).toContainText(
    "No Kaggle run was submitted; each run requires separate quota and privacy approval."
  );
});


test("verified MP4 jobs expose the video player and download link", async ({ page }) => {
  const jobId = "12345678-1234-1234-1234-123456789abc";
  const now = new Date().toISOString();
  await page.route("**/api/v1/health", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({ status: "ok", provider: "kaggle-gated", execution_enabled: true })
  }));
  await page.route("**/api/v1/providers/kaggle/status", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      provider: "kaggle",
      ready: false,
      authenticated: false,
      cli_available: false,
      username: null,
      quota_check: "live_cli",
      quota_available: false,
      gpu_quota_remaining_hours: null,
      gpu_quota_used_hours: null,
      gpu_quota_total_hours: null,
      quota_refresh_at: null,
      max_run_hours: 3,
      message: "Test provider unavailable"
    })
  }));
  await page.route("**/api/v1/jobs?limit=50", route => route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify({
      count: 1,
      items: [{
        id: jobId,
        prompt: "Verified MP4 playback test",
        status: "succeeded",
        progress: 100,
        model: "stabilityai/stable-video-diffusion-img2vid-xt",
        seed: 42,
        motion_bucket_id: 127,
        fps: 7,
        created_at: now,
        updated_at: now,
        error_message: null,
        output_available: true,
        video_url: "/api/v1/jobs/" + jobId + "/video",
        download_url: "/api/v1/jobs/" + jobId + "/download"
      }]
    })
  }));
  await page.route("**/api/v1/jobs/" + jobId + "/video", route => route.fulfill({
    status: 200,
    contentType: "video/mp4",
    body: Buffer.from("000000186674797069736f6d", "hex")
  }));
  await page.route("**/api/v1/jobs/" + jobId + "/download", route => route.fulfill({
    status: 200,
    headers: {
      "content-type": "video/mp4",
      "content-disposition": 'attachment; filename="' + jobId + '.mp4"'
    },
    body: Buffer.from("000000186674797069736f6d", "hex")
  }));

  await page.goto("/");
  const job = page.locator(".job-card").filter({ hasText: "Verified MP4 playback test" });
  await expect(job).toBeVisible();
  await expect(job.locator("video")).toBeVisible();
  await expect(job.getByRole("link", { name: /Download MP4/ })).toHaveAttribute(
    "href", "/api/v1/jobs/" + jobId + "/download"
  );

  const downloadPromise = page.waitForEvent("download");
  await job.getByRole("link", { name: /Download MP4/ }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(jobId + ".mp4");
});
