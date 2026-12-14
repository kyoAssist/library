# KyoAssist library

Frameworks and folders for KyoAssist. Every installation copies this repository into its library under **Public** and looks for changes once a day. Change things here, not in the app: there they are read-only.

## EU laws

| Folder | Law | Text used |
|---|---|---|
| Cybersecurity | DORA, Regulation (EU) 2022/2554 | Official Journal, 32022R2554 |
| | NIS2 Directive (EU) 2022/2555 | 02022L2555-20221227 |
| | NIS2 Implementing Regulation (EU) 2024/2690 | Official Journal, 32024R2690 |
| | Cyber Resilience Act, Regulation (EU) 2024/2847 | 02024R2847-20241120 |
| | Cybersecurity Act, Regulation (EU) 2019/881 | 02019R0881-20250204 |
| | Cyber Solidarity Act, Regulation (EU) 2025/38 | 02025R0038-20250115 |
| Privacy | GDPR, Regulation (EU) 2016/679 | 02016R0679-20160504 |
| | ePrivacy Directive 2002/58/EC | 02002L0058-20091219 |
| | Law Enforcement Directive (EU) 2016/680 | 02016L0680-20160504 |
| | Data protection in the EU institutions, Regulation (EU) 2018/1725 | Official Journal, 32018R1725 |
| Artificial intelligence | AI Act, Regulation (EU) 2024/1689 | 02024R1689-20260727 |

A number that starts with 0 is the consolidated version of the date at its end; amendments after that date are missing. The Official Journal texts are without later amendments and corrections.

**The text is not changed, only cut into rows.** The preamble with its recitals, the closing formula with the signatures and EUR-Lex's amendment marks are left out. `tools/eurlex.py` makes the files and compares each one with its source, character by character.

`onlyTitle` is our reading, not part of the law: 0 is a row that tells an organisation to do something, 1 is information only (definitions, scope, exceptions, tasks of the Commission, Member States or authorities). The list is in `tools/instructions.json`. It is no legal advice.

Source: EUR-Lex, © European Union, https://eur-lex.europa.eu. Only the text in the Official Journal of the European Union is authentic.

## Format

CSV, UTF-8: `titleEN,descriptionEN,identifierId,onlyTitle,level`. The level is the place in the tree: 1.2.3 is under 1.2.
