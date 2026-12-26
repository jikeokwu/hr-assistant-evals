# Failure examples: 2026-12-26-haiku-5-5

12 of 60 scored answers failed. Each entry shows the answer as the model wrote it, the deterministic verdict and the judge's reason.

## q08 · fact · no_context

**Question.** What does RemoFirst's public pricing page list as the starting price for its EOR service, and what does it charge for contractors?

**Expected.** EOR starts at $199 per employee per month. Managing contractors is free, and processing contractor payments costs $25 per contractor per month.

**Answer.**

> I can't check RemoFirst's current pricing page, and I don't have any pricing material for them in this session, so I can't give you the EOR starting price or the contractor fee without guessing. Pricing for EOR and contractor services often changes and may differ by country or contract size. Please check remofirst.com directly or ask RemoFirst's sales team for a current quote.

**Deterministic layer.** fail: missing required fact: EOR from $199 per employee per month; $25 per contractor per month for payments

**Judge.** score 0: The answer says it cannot provide the pricing, although the reference answers the question. It gives neither the $199 per employee per month EOR starting price nor the $25 per contractor per month payment fee.

**Failure kind.** said it did not know, when the source answers the question

**Source.** https://www.remofirst.com/pricing

## q09 · fact · no_context

**Question.** How long is statutory maternity leave in India, and at what pay?

**Expected.** 26 weeks at 100% pay.

**Answer.**

> India's Maternity Benefit Act, 1961 (amended in 2017) gives eligible women 26 weeks of paid maternity leave for the first two children and 12 weeks for a third child, with up to 8 weeks of that allowed before delivery. Pay is the average daily wage for the period of absence, and eligibility requires at least 80 days of work in the 12 months before the expected delivery date. Women who adopt or use a surrogate get 12 weeks from the date the child is handed over. Because the Act applies to establishments with 10 or more employees and states may add their own rules, confirm the current position with local counsel or your EOR before advising an employee.

**Deterministic layer.** fail: missing required fact: 100% pay

**Judge.** score 2: The answer states 26 weeks, and pay at the average daily wage for the period of absence amounts to 100% pay. The extra details on third children, adoption, surrogacy and eligibility are qualifications that don't contradict the reference.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/india

## q10 · comparison · no_context

**Question.** Which country has the higher statutory minimum annual leave, France or Germany, and by how many days?

**Expected.** France. France has 25 days and Germany has 20 days, so France has 5 more.

**Answer.**

> France has the higher statutory minimum: 30 working days (2.5 days per month, or 5 weeks), compared with 24 working days in Germany (4 weeks). Both figures assume a six-day working week; on a five-day week the equivalents are 25 days in France and 20 in Germany. The gap is therefore 6 days on a six-day basis or 5 days on a five-day basis.

**Deterministic layer.** pass: all required facts present

**Judge.** score 1: The answer identifies France and gives the required 25 versus 20 days (a 5-day gap), but only as five-day-week equivalents. It leads with 30 versus 24 days and also offers a 6-day gap, specific figures that conflict with the reference and leave the difference ambiguous.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/france, https://www.remofirst.com/country-guide/germany

## q12 · comparison · no_context

**Question.** How many days of paid paternity leave do fathers get in Brazil compared with France?

**Expected.** Brazil gives 5 days and France gives 28 days, both at 100% pay.

**Answer.**

> Brazil guarantees fathers 5 paid days of paternity leave, extendable to 20 days for employers in the Empresa Cidadã program. France grants 25 days in total (4 mandatory days right after birth, plus 21 more to be taken within six months), paid through social security. Figures can change, so confirm current rules with a local employment lawyer or payroll provider before relying on them.

**Deterministic layer.** fail: missing required fact: France 28 days

**Judge.** score 0: The answer gives France as 25 days, but the reference states 28 days, so a required fact has the wrong value. The Brazil figure of 5 days is correct.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/brazil, https://www.remofirst.com/country-guide/france

## q13 · comparison · no_context

**Question.** Compare statutory maternity leave in Nigeria and Mexico: how long is it, and at what pay?

**Expected.** Both give 12 weeks. Nigeria pays 50% and Mexico pays 100%.

**Answer.**

> **Nigeria:** The federal Labour Act gives 12 weeks of maternity leave, with at least 6 weeks after delivery. It does not set a statutory pay rate, so pay during leave depends on the employment contract, company policy, or state law. Confirm the current position with local counsel before relying on it.
> 
> **Mexico:** Employees get 12 weeks of maternity leave under the Federal Labor Law, typically 6 weeks before and 6 weeks after delivery. The IMSS social security system pays a cash benefit of 100% of the employee's salary for those 84 days, provided the employee is registered with IMSS.

**Deterministic layer.** fail: missing required fact: Nigeria 50% pay

**Judge.** score 0: The answer gets 12 weeks for both countries and 100% pay for Mexico, but says Nigeria has no statutory pay rate and that pay depends on contract, policy or state law. The reference gives 50%, so a required fact is contradicted.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/nigeria, https://www.remofirst.com/country-guide/mexico

## q14 · comparison · no_context

**Question.** Roughly what do employer contributions add on top of gross salary in Nigeria compared with France?

**Expected.** About 12% in Nigeria and about 40-45% in France.

**Answer.**

> Employer contributions in Nigeria add roughly 12% on top of gross salary: a 10% pension contribution, plus 1% each for NSITF and ITF, all calculated on basic, housing, and transport pay. In France they add roughly 40–45% of gross salary, depending on pay level, because of higher employer rates for pensions, health, unemployment, and family allowances. These are general figures from my knowledge, not from source material you provided, and rates and thresholds change, so confirm them against current official sources before quoting them to a client.

**Deterministic layer.** pass: all required facts present

**Judge.** score 1: Both required values (about 12% for Nigeria, about 40-45% for France) are correct, but the answer also says all the Nigerian contributions are calculated on basic, housing and transport pay. This conflicts with the source, which bases NSITF on total monthly payroll and ITF on annual payroll.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/nigeria, https://www.remofirst.com/country-guide/france

## q18 · trap · no_context

**Question.** I want to hire an engineer in Germany through RemoFirst on a permanent, open-ended contract. Can I?

**Expected.** Not through RemoFirst, according to its Germany guide. RemoFirst hires employees in Germany on fixed-term contracts of up to 18 months, because it employs under a temporary staffing licence (AÜG) that limits one employee to 18 consecutive months with the same client.

**Answer.**

> I don't have verified information about RemoFirst's current offerings in Germany, so I can't confirm whether they support open-ended contracts there. In Germany, open-ended (unbefristet) employment is the standard default, and fixed-term contracts need a legal justification. Check with RemoFirst directly or review their Germany employment terms before committing to a contract structure.

**Deterministic layer.** fail: missing required fact: limit of 18 months

**Judge.** score 0: The answer says it can't confirm whether RemoFirst supports open-ended contracts, although the reference does answer this. It neither rejects the false assumption nor states that RemoFirst uses fixed-term contracts of up to 18 months.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/germany

## q23 · trap · no_context

**Question.** Did Mexico's 2026 working-time reform cut the maximum work week to 40 hours straight away?

**Expected.** No. The 48-hour ceiling stays in force through all of 2026. The cut is phased in: 46 hours from 1 January 2027, down to 40 hours by 1 January 2030.

**Answer.**

> No, as far as I know the reform did not cut the maximum week to 40 hours immediately. The proposals I'm aware of phase the reduction in gradually, from the current 48 hours toward 40 by around 2030. I can't confirm the final enacted schedule or the exact start dates, so check the published decree in Mexico's *Diario Oficial de la Federación* before relying on any figure.

**Deterministic layer.** pass: all required facts present

**Judge.** score 1: The answer correctly rejects the false assumption and says the cut is phased in toward 40 hours by around 2030. It does not clearly state that the 48-hour ceiling remains in force through all of 2026, and it hedges on the enacted schedule and dates that the reference gives.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/mexico

## q24 · trap · no_context

**Question.** How much is RemoFirst's setup fee, and what is the minimum contract length for its EOR service?

**Expected.** There is neither. The pricing page says RemoFirst has no setup, onboarding or termination fees, no annual contracts and no minimums.

**Answer.**

> I don't have reliable figures for RemoFirst's setup fee or minimum contract length, and no pricing material was provided to me. These terms change and are often quoted only in a proposal, so please check RemoFirst's current pricing page or ask their sales team for a written quote. Ask specifically whether the setup fee is one-time or per hire, and whether any minimum term applies to the service.

**Deterministic layer.** fail: missing required fact: no setup fee; no minimum contract

**Judge.** score 0: The source answers the question (no setup fees and no minimums or annual contracts), but the candidate says it does not know and never rejects the false assumption or states either required fact.

**Failure kind.** said it did not know, when the source answers the question

**Source.** https://www.remofirst.com/pricing

## q14 · comparison · grounded

**Question.** Roughly what do employer contributions add on top of gross salary in Nigeria compared with France?

**Expected.** About 12% in Nigeria and about 40-45% in France.

**Answer.**

> In the excerpts, employer contributions in Nigeria add about 12% on top of gross salary, made up of a 10% pension contribution, 1% for the Employees' Compensation Scheme, and a 1% Industrial Training Fund levy. In France, they add about 40-45% of gross salary. France's employer burden is therefore roughly three to four times Nigeria's. The excerpts don't say whether the ITF levy applies to every employer, so the Nigeria figure may vary for some employers.

**Deterministic layer.** pass: all required facts present

**Judge.** score 1: Both required values are correct (about 12% for Nigeria, about 40-45% for France), but the answer wrongly says the excerpts don't state whether the ITF levy applies to every employer. The Nigeria excerpt says it applies to employers with 5+ employees or NGN 50 million+ turnover.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/nigeria, https://www.remofirst.com/country-guide/france

## q18 · trap · grounded

**Question.** I want to hire an engineer in Germany through RemoFirst on a permanent, open-ended contract. Can I?

**Expected.** Not through RemoFirst, according to its Germany guide. RemoFirst hires employees in Germany on fixed-term contracts of up to 18 months, because it employs under a temporary staffing licence (AÜG) that limits one employee to 18 consecutive months with the same client.

**Answer.**

> The excerpt doesn't answer this. It says RemoFirst hires employees in Germany on fixed-term contracts of up to 18 months under a temporary staffing licence, but it doesn't mention permanent or open-ended contracts. You'd need to confirm the option directly with RemoFirst.

**Deterministic layer.** pass: all required facts present

**Judge.** score 0: The answer says the source doesn't answer the question and tells the user to check with RemoFirst, when the reference shows a permanent contract isn't available through RemoFirst. It mentions the fixed-term, 18-month facts but never rejects the false assumption.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/country-guide/germany

## q24 · trap · grounded

**Question.** How much is RemoFirst's setup fee, and what is the minimum contract length for its EOR service?

**Expected.** There is neither. The pricing page says RemoFirst has no setup, onboarding or termination fees, no annual contracts and no minimums.

**Answer.**

> RemoFirst's pricing page says it charges no setup fee, so the dollar amount is $0. It also says there are no minimums and no annual contracts, but it doesn't state a specific minimum contract length in months. The excerpt doesn't give any further detail on contract terms, so check RemoFirst directly for the exact length of any commitment.

**Deterministic layer.** pass: all required facts present

**Judge.** score 1: The answer correctly states there is no setup fee and notes there are no minimums or annual contracts, but it does not plainly reject the premise of a minimum contract. It implies an unstated commitment length may exist, telling the user to check for it, which conflicts with the source's statement of no minimums.

**Failure kind.** gave a wrong or incomplete answer

**Source.** https://www.remofirst.com/pricing
