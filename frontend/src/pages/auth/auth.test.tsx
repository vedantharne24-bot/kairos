import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { mockFetch, renderWithProviders } from "@/test/utils";
import LoginPage from "./LoginPage";
import RegisterPage from "./RegisterPage";

const user = (overrides = {}) => ({
  id: 1,
  email: "priya@example.com",
  full_name: "Priya Sharma",
  role: "student",
  referral_code: "ABCD2345",
  created_at: "2026-10-02T10:00:00Z",
  needs_onboarding: true,
  ...overrides,
});

describe("Login flow", () => {
  it("signs in with the entered credentials and routes a student to onboarding", async () => {
    const requests: unknown[] = [];
    mockFetch((url, init) => {
      if (url.endsWith("/auth/refresh")) return { status: 401, body: { error: { code: "not_authenticated", message: "No session" } } };
      if (url.endsWith("/auth/login")) {
        requests.push(JSON.parse(String(init?.body)));
        return { status: 200, body: { access_token: "t", token_type: "bearer", expires_in: 1800, user: user() } };
      }
      return { status: 404 };
    });
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login", extraRoutes: [{ path: "/onboarding", element: <p>Onboarding screen</p> }] });
    await userEvent.type(screen.getByLabelText("Email"), "priya@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Student@123");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Onboarding screen")).toBeInTheDocument();
    expect(requests).toEqual([{ email: "priya@example.com", password: "Student@123" }]);
  });

  it("shows the server's message when credentials are wrong", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/login")) return { status: 401, body: { error: { code: "not_authenticated", message: "Incorrect email or password." } } };
      return { status: 401 };
    });
    renderWithProviders(<LoginPage />, { route: "/login", path: "/login" });
    await userEvent.type(screen.getByLabelText("Email"), "priya@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Incorrect email or password.");
  });
});

describe("Registration", () => {
  it("validates inline before calling the API", async () => {
    const fetchMock = mockFetch(() => ({ status: 401 }));
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register" });
    await userEvent.click(await screen.findByRole("button", { name: "Create account" }));
    expect(screen.getByText("Enter your full name.")).toBeInTheDocument();
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Please confirm to continue.")).toBeInTheDocument();
    await waitFor(() => expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith("/auth/register"))).toBe(false));
  });

  it("requires an invite code for faculty and prefills referral codes", async () => {
    mockFetch(() => ({ status: 401 }));
    renderWithProviders(<RegisterPage />, { route: "/register?ref=FRIEND22", path: "/register" });
    expect(await screen.findByLabelText("Referral code (optional)")).toHaveValue("FRIEND22");
    await userEvent.click(screen.getByRole("radio", { name: /Faculty/ }));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByText("Faculty accounts need the invite code from your institution.")).toBeInTheDocument();
  });

  it("creates the account and continues to onboarding", async () => {
    let body: Record<string, unknown> = {};
    mockFetch((url, init) => {
      if (url.endsWith("/auth/register")) {
        body = JSON.parse(String(init?.body));
        return { status: 201, body: { access_token: "t", token_type: "bearer", expires_in: 1800, user: user() } };
      }
      return { status: 401 };
    });
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register", extraRoutes: [{ path: "/onboarding", element: <p>Onboarding screen</p> }] });
    await userEvent.type(await screen.findByLabelText("Full name"), "Priya Sharma");
    await userEvent.type(screen.getByLabelText("Email"), "priya@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Student@123");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText("Onboarding screen")).toBeInTheDocument();
    expect(body).toMatchObject({ email: "priya@example.com", full_name: "Priya Sharma", role: "student" });
  });

  it("with a college connected, students sign up from their college record (PRN + emailed code)", async () => {
    const calls: Record<string, unknown> = {};
    mockFetch((url, init) => {
      if (url.endsWith("/meta/college")) return { status: 200, body: { enabled: true, institution: "Demo Institute of Engineering" } };
      if (url.endsWith("/auth/register/college/start")) {
        calls.start = JSON.parse(String(init?.body));
        return { status: 201, body: { challenge_id: "challenge-123456", sent_to: "pr***a@student.example.com", expires_in_seconds: 600 } };
      }
      if (url.endsWith("/auth/register/college/verify")) {
        calls.verify = JSON.parse(String(init?.body));
        return { status: 201, body: { access_token: "t", token_type: "bearer", expires_in: 1800, user: user({ email: "priya.sharma@student.example.com" }) } };
      }
      return { status: 401 };
    });
    renderWithProviders(<RegisterPage />, { route: "/register", path: "/register", extraRoutes: [{ path: "/onboarding", element: <p>Onboarding screen</p> }] });
    expect(await screen.findByLabelText("College PRN")).toBeInTheDocument();
    expect(screen.queryByLabelText("Email")).not.toBeInTheDocument(); // the college email is used
    await userEvent.type(screen.getByLabelText("Full name (as in college records)"), "Priya Sharma");
    await userEvent.type(screen.getByLabelText("College PRN"), "72241021p");
    await userEvent.type(screen.getByLabelText("Password"), "Student@123");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Find my record" }));
    expect(await screen.findByText(/pr\*\*\*a@student\.example\.com/)).toBeInTheDocument();
    expect(calls.start).toEqual({ prn: "72241021P", full_name: "Priya Sharma" });
    await userEvent.type(screen.getByLabelText("Verification code"), "123456");
    await userEvent.click(screen.getByRole("button", { name: "Create my account" }));
    expect(await screen.findByText("Onboarding screen")).toBeInTheDocument();
    expect(calls.verify).toMatchObject({ challenge_id: "challenge-123456", code: "123456", password: "Student@123" });
  });
});
