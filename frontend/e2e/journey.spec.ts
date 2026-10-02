import { expect, test, type Page } from "@playwright/test";

const PASSWORD = "Kairos@2026";

async function signIn(page: Page, email: string) {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
}

test("Awareness & consideration: landing page runs the real model and links to the model card", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Know where you stand");
  const demo = page.locator("#demo");
  await demo.scrollIntoViewIfNeeded();
  await expect(demo.getByText("Live model output")).toBeVisible();
  await expect(demo.getByText(/^pass/)).toBeVisible();
  await expect(demo.getByText("What's driving it")).toBeVisible();
  await page.getByRole("link", { name: "Read the model card" }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("How the prediction");
  await expect(page.getByText("Synthetic training data.")).toBeVisible();
});

test("Decision → onboarding → first prediction: a new student completes setup through the UI", async ({ page }) => {
  const email = `e2e.${Date.now()}@student.example.com`;
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Test Student");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill("Student@2026");
  await page.getByRole("checkbox").check();
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/onboarding$/);

  // 1. profile
  await page.getByLabel("Class").selectOption({ label: "TE-COMP-A — Third Year Computer Engineering — Division A (Sem 5)" });
  await page.getByLabel("Roll number").fill(`TA-${String(Date.now()).slice(-3)}`);
  await page.getByPlaceholder("8.1").fill("8.0");
  await page.getByRole("button", { name: "Continue" }).click();

  // 2. subjects (core subjects pre-selected)
  await page.getByRole("button", { name: /Continue with 5 subjects/ }).click();

  // 3. academic data for the first subject, through the real editor
  await expect(page.getByText("Add what you know so far.")).toBeVisible();
  await page.getByLabel("Scored").fill("21");
  await page.getByRole("button", { name: "Add assessment" }).click();
  await expect(page.getByText("Assessment added")).toBeVisible();
  await page.getByLabel("Attended").fill("28");
  await page.getByLabel("Held").fill("32");
  await page.getByRole("button", { name: "Save attendance" }).click();
  await expect(page.getByText("Attendance saved")).toBeVisible();
  for (let i = 0; i < 4; i++) await page.getByRole("button", { name: "Increase Given so far" }).click();
  for (let i = 0; i < 3; i++) await page.getByRole("button", { name: "Increase Completed" }).click();
  await page.getByRole("button", { name: "Save", exact: true }).first().click();
  await expect(page.getByText("Assignments saved")).toBeVisible();
  await page.getByRole("button", { name: "Save estimate" }).click();
  await expect(page.getByText("Weekly estimate saved")).toBeVisible();
  await page.getByRole("button", { name: "Continue", exact: true }).click();

  // 4. preferences (defaults)
  await expect(page.getByText("How do you like to study?")).toBeVisible();
  await page.getByRole("button", { name: "Continue", exact: true }).click();

  // 5. review & generate → first-prediction reveal
  await expect(page.getByText("Ready for your first prediction.")).toBeVisible();
  await page.getByRole("button", { name: "Generate my prediction" }).click();
  await expect(page).toHaveURL(/\/app\/insight\?reveal=1/, { timeout: 30_000 });
  await expect(page.getByRole("dialog", { name: "Your first prediction" })).toBeVisible();
  await page.getByRole("button", { name: "Show me" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("What the model");
  await expect(page.getByText(/AI-generated estimate/)).toBeVisible();
});

test("Usage: Priya sees an explained prediction, simulates changes and completes a plan task", async ({ page }) => {
  await signIn(page, "priya.sharma@student.example.com");
  await expect(page).toHaveURL(/\/app$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Priya");
  await expect(page.getByText("Needs attention first")).toBeVisible();
  await expect(page.getByText("Operating Systems").first()).toBeVisible();

  await page.getByRole("link", { name: "Why this prediction?" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("What the model");
  await page.getByRole("radio", { name: "OS" }).click();
  await expect(page.getByRole("heading", { name: "Operating Systems", exact: true })).toBeVisible();
  await expect(page.getByRole("table", { name: /How each factor moves the prediction/ })).toBeVisible();
  await expect(page.getByText("Why this subject is flagged")).toBeVisible();

  // What-if: more study time should raise the simulated score
  await page.getByLabel("Self-study per week").fill("8");
  await expect(page.getByText(/Model estimate of how the prediction responds/)).toBeVisible();
  await expect(page.locator("text=With these changes").locator("..").locator("p").last()).not.toHaveText("");

  // Study plan: complete a task, which logs study time
  await page.goto("/app/plan");
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Your week");
  await page.getByRole("checkbox", { name: /^Mark done:/ }).first().click();
  await expect(page.getByText(/Logged .* of|Your study time moved the prediction/)).toBeVisible();

  // Weekly report renders and offers a PDF
  await page.goto("/app/reports");
  await page.getByRole("link", { name: /Week of/ }).first().click();
  await expect(page.getByRole("button", { name: "Download PDF" })).toBeVisible();
});

test("Faculty: class analytics, attention list and consent-gated drill-down", async ({ page }) => {
  await signIn(page, "meera.deshpande@faculty.example.com");
  await expect(page).toHaveURL(/\/faculty$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("The class at a");
  await expect(page.getByText("Engagement trends")).toBeVisible();

  await page.getByRole("link", { name: "Students", exact: true }).first().click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Who needs a");
  await expect(page.getByRole("row").nth(1)).toBeVisible(); // list loaded
  const search = page.getByRole("searchbox", { name: /Search students/ });
  await search.fill("Priya");
  await expect(search).toHaveValue("Priya");
  await expect(page.getByText(/^1 student · page 1 of 1/)).toBeVisible();
  const priyaRow = page.getByRole("row", { name: /Priya Sharma/ });
  await expect(priyaRow).toBeVisible();
  await priyaRow.getByRole("button", { name: /View details for Priya Sharma/ }).click();
  await expect(page.getByText(/Shown with the student's consent/)).toBeVisible();
});
