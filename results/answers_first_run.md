# Answer results (first run, before the fixes)

Kept for comparison. The README explains the two bugs this run found; answers.md is the run after the fixes.

LLM: gemini `gemini-3.5-flash-lite`, run on 2026-12-12.
50 test questions (0 verified by hand) and 11 questions the manuals cannot answer.

## Questions the manuals can answer

| Type | Questions | Answered | Right section | Wrong section | Has safety checks | Said no match | Errors |
|---|---|---|---|---|---|---|---|
| code | 20 | 100% | 100% | 0% | 100% of answered | 0% | 0 |
| symptom | 18 | 94% | 89% | 6% | 100% of answered | 6% | 0 |
| procedure | 12 | 58% | 50% | 8% | 100% of answered | 42% | 0 |
| all | 50 | 88% | 84% | 4% | 100% of answered | 12% | 0 |

- Lines removed by the word-for-word check: 0 of 347 (0%). These were made up or changed by the LLM and were never shown.
- Average time per answer: 1.9 s.

## Questions the manuals cannot answer

Correctly said "no good match": 11 of 11.

| Question | No match? | What the app said |
|---|---|---|
| ACS355 fault 9999 | yes | That fault code is not in the loaded manuals. |
| FC 51 alarm 250 | yes | That fault code is not in the loaded manuals. |
| Siemens G120 shows fault F30001 | yes | No manual section is close enough to this question. |
| PowerFlex 525 fault F004 | yes | That fault code is not in the loaded manuals. |
| Siemens G120 fault 0004 | yes | The manual sections found do not describe this problem. |
| how do I replace the conveyor belt tracking roller | yes | The manual sections found do not describe this problem. |
| PLC ladder logic timer example | yes | The manual sections found do not describe this problem. |
| torque spec for the gearbox mounting bolts | yes | The manual sections found do not describe this problem. |
| hydraulic pump is noisy and losing pressure | yes | No manual section is close enough to this question. |
| robot teach pendant shows a collision error | yes | No manual section is close enough to this question. |
| forklift battery will not charge | yes | No manual section is close enough to this question. |

## Every test question

| Q | Type | Result | Safety checks | Lines removed | Fault shown / reason |
|---|---|---|---|---|---|
| Q1 | code | right section | 3 | 0 | Fault 0001: OVERCURRENT (2310) 0305 bit 0 |
| Q2 | code | right section | 3 | 0 | Fault 0002: DC OVERVOLT (3210) 0305 bit 1 |
| Q3 | code | right section | 2 | 0 | Fault 0003: DEV OVERTEMP (4210) 0305 bit 2 |
| Q4 | code | right section | 3 | 0 | Fault 0006: DC UNDERVOLT (3220) 0305 bit 5 |
| Q5 | code | right section | 3 | 0 | Fault 0009: MOT OVERTEMP (4310) 0305 bit 8 (programmable fau |
| Q6 | code | right section | 3 | 0 | Fault 0012: MOTOR STALL (7121) 0305 bit 11 (programmable fau |
| Q7 | code | right section | 3 | 0 | Fault 0016: EARTH FAULT (2330) 0305 bit 15 (programmable fau |
| Q8 | code | right section | 2 | 0 | Fault 0022: SUPPLY PHASE (3130) 0306 bit 5 (programmable fau |
| Q9 | code | right section | 3 | 0 | Fault 0034: MOTOR PHASE (FF56) 0306 bit 14 |
| Q10 | code | right section | 3 | 0 | Fault 0044: SAFE TORQUE OFF (FFA0) 0307 bit 4 |
| Q11 | code | right section | 2 | 0 | Alarm 2001: OVERCURRENT 0308 bit 0 (programmable fault funct |
| Q12 | code | right section | 3 | 0 | Alarm 2026: INPUT PHASE LOSS 0309 bit 9 (programmable fault  |
| Q13 | code | right section | 2 | 0 | Alarm 2021: START ENABLE 1 MISSING 0309 bit 4 |
| Q14 | code | right section | 5 | 0 | Alarm 5011: Drive is controlled from another source. |
| Q15 | code | right section | 3 | 0 | Warning/Alarm 4: Mains phase loss(1) |
| Q16 | code | right section | 2 | 0 | Warning/Alarm 13: Overcurrent |
| Q17 | code | right section | 8 | 0 | Warning/Alarm 16: Short circuit |
| Q18 | code | right section | 8 | 0 | Warning/Alarm 30: Motor phase U missing |
| Q19 | code | right section | 8 | 0 | Warning/Alarm 84: The connection between drive and LCP is lo |
| Q20 | code | right section | 4 | 0 | Warning/Alarm 59: Current limit |
| Q21 | symptom | right section | 3 | 0 | Fault 0001: OVERCURRENT (2310) 0305 bit 0 |
| Q22 | symptom | no_match | 0 | 0 | The manual sections found do not describe this problem. |
| Q23 | symptom | right section | 2 | 0 | Fault 0003: DEV OVERTEMP (4210) 0305 bit 2 |
| Q24 | symptom | right section | 2 | 0 | Fault 0004: SHORT CIRC (2340) 0305 bit 3 |
| Q25 | symptom | right section | 2 | 0 | Fault 0006: DC UNDERVOLT (3220) 0305 bit 5 |
| Q26 | symptom | right section | 3 | 0 | Fault 0007: AI1 LOSS (8110) 0305 bit 6 (programmable fault f |
| Q27 | symptom | right section | 3 | 0 | Fault 0009: MOT OVERTEMP (4310) 0305 bit 8 (programmable fau |
| Q28 | symptom | right section | 3 | 0 | Fault 0010: PANEL LOSS (5300) 0305 bit 9 (programmable fault |
| Q29 | symptom | right section | 3 | 0 | Fault 0012: MOTOR STALL (7121) 0305 bit 11 (programmable fau |
| Q30 | symptom | right section | 3 | 0 | Fault 0016: EARTH FAULT (2330) 0305 bit 15 (programmable fau |
| Q31 | symptom | right section | 3 | 0 | Fault 0017: UNDERLOAD (FF6A) 0306 bit 0 (programmable fault  |
| Q32 | symptom | WRONG section | 2 | 0 | Input phase loss |
| Q33 | symptom | right section | 3 | 0 | Fault 0034: MOTOR PHASE (FF56) 0306 bit 14 |
| Q34 | symptom | right section | 2 | 0 | Warning/Alarm 10: Motor ETR overtemperature |
| Q35 | symptom | right section | 2 | 0 | Warning/Alarm 4: Mains phase loss(1) |
| Q36 | symptom | right section | 4 | 0 | Warning/Alarm 7: DC overvoltage(1) |
| Q37 | symptom | right section | 8 | 0 | Warning/Alarm 84: The connection between drive and LCP is lo |
| Q38 | symptom | right section | 3 | 0 | Warning/Alarm 30: Motor phase U missing |
| Q39 | procedure | right section | 3 | 0 |  |
| Q40 | procedure | right section | 4 | 0 |  |
| Q41 | procedure | no_match | 0 | 0 | No repair steps could be confirmed in the manual text. |
| Q42 | procedure | no_match | 0 | 0 | No repair steps could be confirmed in the manual text. |
| Q43 | procedure | right section | 3 | 0 |  |
| Q44 | procedure | right section | 2 | 0 |  |
| Q45 | procedure | no_match | 0 | 0 | The manual sections found do not describe this problem. |
| Q46 | procedure | right section | 4 | 0 |  |
| Q47 | procedure | WRONG section | 3 | 0 | Fault 0044: SAFE TORQUE OFF (FFA0) 0307 bit 4 |
| Q48 | procedure | no_match | 0 | 0 | No repair steps could be confirmed in the manual text. |
| Q49 | procedure | no_match | 0 | 0 | The manual sections found do not describe this problem. |
| Q50 | procedure | right section | 4 | 0 |  |
