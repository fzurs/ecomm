import { config } from "@workspace/eslint-config/react-internal"

/** @type {import("eslint").Linter.Config} */
export default [
  { ignores: ["dist/**", "src/routeTree.gen.ts"] },
  ...config,
  { rules: { "react/no-children-prop": ["error", { allowFunctions: true }] } },
]
