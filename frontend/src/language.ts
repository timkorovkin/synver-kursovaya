/** Подсветка синтаксиса SynVer-PL для редактора Monaco. */
export const LANG_ID = "synver";

export function registerLanguage(monaco: any) {
  if (monaco.languages.getLanguages().some((l: any) => l.id === LANG_ID)) return;
  monaco.languages.register({ id: LANG_ID });
  monaco.languages.setMonarchTokensProvider(LANG_ID, {
    keywords: ["shared", "bool", "int", "process", "await", "if", "else", "loop", "skip", "spec",
               "true", "false", "deadlock_free", "hole", "in"],
    temporal: ["X", "F", "G", "U", "R"],
    tokenizer: {
      root: [
        [/\/\/.*$/, "comment"],
        [/\/\*/, "comment", "@comment"],
        [/\?\?[A-Za-z_]\w*/, "variable.predefined"],
        [/"[^"]*"/, "string"],
        [/[A-Za-z_$][\w$]*(?=\s*:)/, "type.identifier"],
        [/[A-Za-z_$][\w$]*/, { cases: { "@keywords": "keyword", "@temporal": "keyword.control", "@default": "identifier" } }],
        [/\d+/, "number"],
        [/->|<->|&&|\|\||==|!=|<=|>=|\.\./, "operator"],
      ],
      comment: [
        [/[^/*]+/, "comment"],
        [/\*\//, "comment", "@pop"],
        [/[/*]/, "comment"],
      ],
    },
  });
}
