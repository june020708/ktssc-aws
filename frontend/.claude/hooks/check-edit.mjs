// 파일을 고치기 직전에 검사한다. 통과는 종료 코드 0, 막기는 2.
// 검사 중에 오류가 나도 통과시키지 않고 막는다.
import fs from "node:fs";
import path from "node:path";

const SECRET_PATTERNS = [
  ["OpenAI 키", /(?<![A-Za-z0-9])sk-(?:(?:proj|svcacct|admin)-[A-Za-z0-9_-]{20,}|[A-Za-z0-9]{20,})/],
  ["AWS 키", /(?<![A-Za-z0-9])(?:AKIA|ASIA)[A-Z0-9]{16}(?![A-Za-z0-9])/],
  ["AWS 비밀 키", /secret_?access_?key["']?\s*[:=]\s*["']?[A-Za-z0-9/+]{40}/i],
];

function block(reason) {
  process.stderr.write(`[수정 막음] ${reason}\n`);
  process.exitCode = 2;
}

// 바로가기 폴더로 돌아가는 경우까지 보려고, 실제로 있는 상위 폴더의 진짜 경로를 구한다.
function realPath(file, p) {
  const rest = [];
  let dir = file;
  while (!fs.existsSync(dir)) {
    const parent = p.dirname(dir);
    if (parent === dir) return file;
    rest.unshift(p.basename(dir));
    dir = parent;
  }
  return p.join(fs.realpathSync.native(dir), ...rest);
}

// Windows는 이름 끝의 점과 공백, ":" 뒤를 무시하고 대소문자를 구분하지 않는다.
function parts(file) {
  return file
    .normalize("NFC")
    .replace(/^[A-Za-z]:/, "")
    .split(/[\\/]+/)
    .map((name) => name.replace(/:.*$/, "").replace(/[. ]+$/, "").toLowerCase())
    .filter(Boolean);
}

function check(raw) {
  const input = JSON.parse(raw.replace(/^\uFEFF/, ""));
  const tool = input.tool_input;
  const file = tool?.file_path ?? tool?.notebook_path;
  if (typeof file !== "string" || file === "") {
    return "어느 파일을 고치는지 알 수 없어서 막았습니다.";
  }

  const p = /^[A-Za-z]:|\\/.test(file) ? path.win32 : path.posix;
  const full = p.resolve(input.cwd ?? "", file);
  for (const names of [parts(full), parts(realPath(full, p))]) {
    if (names.at(-1)?.startsWith(".env")) {
      return ".env 파일에는 비밀값이 들어갈 수 있어 고칠 수 없습니다. 필요하면 사용자가 직접 고쳐 주세요.";
    }
    if (names.includes("디자인")) {
      return "디자인 폴더는 참고만 합니다. 화면은 src 폴더에서 고쳐 주세요.";
    }
  }

  // 새로 쓰는 내용만 본다. old_string은 키를 지울 때 필요하므로 검사하지 않는다.
  const { file_path, notebook_path, old_string, ...written } = tool;
  const text = Object.values(written).map((v) => (typeof v === "string" ? v : JSON.stringify(v))).join("\n");
  for (const [name, pattern] of SECRET_PATTERNS) {
    if (pattern.test(text)) {
      return `${name}처럼 보이는 값이 있어 막았습니다. 화면 코드는 누구나 볼 수 있으니 키는 서버에만 두세요.`;
    }
  }
  return null;
}

try {
  const reason = check(fs.readFileSync(0, "utf8"));
  if (reason) block(reason);
} catch {
  // 오류 내용에 키 값이 섞일 수 있어 그대로 보여 주지 않는다.
  block("검사 중에 오류가 나서 안전을 위해 막았습니다. .claude/hooks/check-edit.mjs를 확인해 주세요.");
}
