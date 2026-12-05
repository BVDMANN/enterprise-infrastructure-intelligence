import fs from "node:fs";

export function classifyNpmAudit(report, auditExitCode) {
  if (!Number.isInteger(auditExitCode) || auditExitCode < 0) {
    return { status: "ERROR", exitCode: 2, message: "Invalid npm audit exit code." };
  }
  if (auditExitCode > 1) {
    return { status: "ERROR", exitCode: 2, message: `npm audit tooling failed with exit code ${auditExitCode}.` };
  }

  const counts = report?.metadata?.vulnerabilities;
  const keys = ["total", "critical", "high", "moderate", "low", "info"];
  if (!counts || keys.some((key) => !Number.isInteger(counts[key]) || counts[key] < 0)) {
    return { status: "ERROR", exitCode: 2, message: "npm audit vulnerability metadata is missing or invalid." };
  }
  if (keys.slice(1).reduce((sum, key) => sum + counts[key], 0) !== counts.total) {
    return { status: "ERROR", exitCode: 2, message: "npm audit severity counts do not match the total." };
  }

  const names = Object.entries(report.vulnerabilities ?? {}).map(
    ([name, item]) => `- ${name}: ${item.severity ?? "unknown"}`,
  );
  if (auditExitCode === 1 && counts.total === 0) {
    return { status: "ERROR", exitCode: 2, message: "npm audit exited 1 without vulnerability findings.", counts, names };
  }
  if (auditExitCode === 1 && counts.high + counts.critical === 0) {
    return { status: "ERROR", exitCode: 2, message: "npm audit exited 1 but metadata contains no high/critical finding.", counts, names };
  }
  if (auditExitCode === 0 && counts.high + counts.critical > 0) {
    return { status: "ERROR", exitCode: 2, message: "npm audit exited 0 despite high/critical findings.", counts, names };
  }
  if (auditExitCode === 1) {
    return { status: "FINDINGS (blocking)", exitCode: 1, message: "High/critical vulnerabilities remain unresolved.", counts, names };
  }
  if (counts.total > 0) {
    return { status: "FINDINGS (report-only / below threshold)", exitCode: 0, message: "Findings are below the configured high/critical blocking threshold.", counts, names };
  }
  return { status: "CLEAN", exitCode: 0, message: "No known vulnerabilities were reported.", counts, names };
}

export function parseAndClassifyNpmAudit(rawJson, auditExitCode) {
  try {
    return classifyNpmAudit(JSON.parse(rawJson), auditExitCode);
  } catch (error) {
    return { status: "ERROR", exitCode: 2, message: `Could not parse npm audit JSON: ${error.message}` };
  }
}

function main() {
  const [reportPath, rawExitCode] = process.argv.slice(2);
  const auditExitCode = Number(rawExitCode);
  let result;
  try {
    result = parseAndClassifyNpmAudit(fs.readFileSync(reportPath, "utf8"), auditExitCode);
  } catch (error) {
    result = { status: "ERROR", exitCode: 2, message: `Could not read npm audit JSON file: ${error.message}` };
  }

  const counts = result.counts;
  const lines = [
    `### Node dependency audit — ${result.status}`,
    `npm audit exit code: ${auditExitCode}`,
    ...(counts ? [`Total: ${counts.total}; critical: ${counts.critical}; high: ${counts.high}; moderate: ${counts.moderate}; low: ${counts.low}; info: ${counts.info}`] : []),
    ...(result.names?.length ? result.names : ["No affected package names were returned."]),
    result.message,
    "",
  ];
  const summary = lines.join("\n");
  if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, summary);
  console.log(summary);
  if (result.status === "ERROR") console.error(result.message);
  process.exit(result.exitCode);
}

if (process.argv[1] && import.meta.url === new URL(`file://${process.argv[1]}`).href) main();
