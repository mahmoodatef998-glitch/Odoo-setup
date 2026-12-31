# Spec — `x4u_account`: قوايم الحسابات، الـ PDC، حقوق الملكية، Receivables & Payables، والتسوية التلقائية — v0.2

- الحالة: **اتوافق عليها 2026-11-07** (طلب المستخدم، واختار "Full PDC cycle"). اتنفّذت في `x4u_account` 18.0.1.0.0، و `x4u_sale` 18.0.2.1.1، و `x4u_purchase` 18.0.1.0.1.
- v0.2 (2026-11-07): الطلب التاني (Journal Items، Petty Cash، الـ Capital، Payments + Due List، التسوية التلقائية، Receivable & Payable) ← §1 (1b، 2b)، §2 P8، §3، §4، §5. المستخدم اختار الاقتراح في الأربع أسئلة. اتنفّذت في `x4u_account` 18.0.1.1.0.
- v0.7 (2026-11-07): المرحلة 5، الرقابة والتقارير ← §12 شيكات العملاء، §13 القفل الشهري والسنة المالية، §14 التقارير الإدارية، §15 الربحية لكل Job Order. المستخدم اختار الاقتراح في الأربع أسئلة. اتنفّذت في `x4u_account` 18.0.1.6.0 و `x4u_job_order` 18.0.1.5.0.
- v0.9 (2026-11-19، ✅ المستخدم: "شهر 1 مثلا مصاريفنا كانت كام ومرتبات وكهرباء وكل حاجه ودخلنا كام وصافي الربح كام"): **4U Monthly P&L**، عمود لكل شهر في السنة والإجمالي (§17). بتتنفّذ في `x4u_account` 18.0.1.8.0. وربحية كل أوردر في [x4u_job_order §0.14](x4u_job_order.md).
- v0.8 (2026-11-18): **قايمة Reporting كاملة** زي الصور اللي بعتها المستخدم (§16). المستخدم اختار: **مترتبة من غير تكرار**، و**تقارير الـ Excel تفتح الشاشة وتدوس Export XLSX**، و**MIS Budgets**. بتتنفّذ في `x4u_account` 18.0.1.7.0.
- v0.10 (2026-11-21، ✅ المستخدم: "حمله"): **سعر الإسترليني كل يوم** من الـ ECB عن طريق ربط الدولار (§18). بتتنفّذ في `x4u_account` 18.0.1.9.0 مع OCA `currency_rate_update`.
- v0.11 (2026-11-24، ✅ المستخدم: "الاتنين بيستخدموا نفس شجره الحسابات فعاوزك تطبقها علي الفور يو بردو وبعدين هنعمل زيها علي ال ata"، و "علشان نطبها ونسحب منها تقارير"): **شجرة حسابات Focus** على 4U و ATA (§19). بتتنفّذ في `x4u_account` 18.0.1.10.0.
- v0.12 (2026-11-24، UAT مع المحاسبين على الـ pilot، Phase 1؛ ✅ المستخدم: "خليه زي ماهم عاوزين"، و "عاوز سعرها الماتيريال الي موجوده تتسعر بالقيمه الي بنشتريها من الموردين والسعر العام يكون هو المتوسط"، و "سيبك من ال ATA خالص دلوقت"): **تقييم المخزون والتصنيع والسيريال** (§20). بتتنفّذ في `x4u_account` 18.0.1.11.0 و `x4u_job_order` 18.0.1.16.0، على 4U بس.
- v0.13 (2026-11-25، UAT Phase 3؛ ✅ المستخدم: TRN "وقت ال confirm"، والترقيم "خليه الأنسب بالنسبالك"، و `4U-INV` "تمام"): **الترقيم، والـ TRN، والـ VAT 5%** (§21). بتتنفّذ في `x4u_account` 18.0.1.12.0، و `x4u_setup_base` 18.0.1.0.8، و `x4u_purchase` 18.0.1.2.0.
- v0.14 (2026-11-25، UAT Phase 4؛ ✅ المستخدم: "عاوزين نبدا في المرحله الرابعه والاخيره"): **الحساب المقابل، و Dr / Cr، والضغط على السطر يفتح المستند، وتجربة كل role** (§22). بتتنفّذ في `x4u_account` 18.0.1.13.0 و tests في `x4u_roles`.
- v0.15 (2026-11-28، ✅ المستخدم: "Yes, both"): **Stock Value**: قيمة المخزن في أي تاريخ بالفئة والصنف، وكل سيريال بتكلفته، قصاد رصيد حسابات المخزون (§23). بتتنفّذ في `x4u_account` 18.0.1.18.0.
- v0.18 (2026-12-05، مراجعة الـ Go-live؛ ✅ المستخدم: "Yes, start"): **"Tax Invoice" على الفاتورة، والمنتج المخزني من أوردر البيع بس** (§26). بتتنفّذ في `x4u_account` 18.0.1.21.0.
- المرجع: [docs/modules/06-accounting.md](../modules/06-accounting.md).
- العلامات: ✅ متفق عليه · 🟡 مستني قرارك · 🔵 مستني المحاسب

## 1. القوايم (Accounting)
| # | الطلب | التنفيذ | الحالة |
|---|---|---|---|
| 1 | الـ Assets جوه الـ Accounting | قايمة **Assets** (Assets، Compute Assets) بقت جوه **Accounting › Accounting** بعد "Payments and due list". إعداداتها (Asset Profiles، Groups) وتقاريرها فضلوا مكانهم | ✅ |
| 2 | مفيش Products في Customers و Vendors | القايمتين اتقفلوا (مش اتمسحوا). المنتجات موجودة في Sales و Purchase و Inventory | ✅ |
| 3 | Customers › Sales Orders ← **Sales Section** | اسم القايمة بس (`x4u_sale`). المحتوى زي ما هو: الـ SOs المتأكدة | ✅ |
| 4 | Vendors › Bills ← **Invoices** | اسم القايمة بس، زي Customers › Invoices. المستند نفسه لسه اسمه Vendor Bill في Odoo | ✅ |
| 5 | Vendors › Purchase Orders ← **DR** (Debit) | اسم القايمة بس (`x4u_purchase`). المحتوى زي ما هو: الـ POs وحالة الـ PI والدفع | ✅ |
| 6 | Vendors › **PDC Cheques** | §2 | ✅ |
| 1b | **Journal Items** | للـ Chief Accountant بس (Accounting Manager: أدوار Accountant و General Manager و Administrator). الباقي يستخدم Journal Entries والـ General Ledger | ✅ |
| 2b | Cash Registers ← **Petty Cash** | القايمة، والـ Cash journal، وحسابه بقوا اسمهم Petty Cash | ✅ |
| 4/6 | **Receivables & Payables** | قايمة جديدة بين Vendors و Accounting: Customer Due List، Vendor Due List (بأيام التأخير)، Customer Balances، Vendor Balances، Payments and Due List (اتنقلت هنا)، Aged Partner Balance، Open Items | ✅ §5 |

- لو الموديول اتشال (uninstall)، قوايم Odoo بترجع زي ما كانت.

## 2. الـ PDC (شيكات آجلة للموردين)
الدورة:
```
فاتورة المورد ← Register Payment ← Payment Method: PDC Cheque ← رقم الشيك + تاريخ الشيك
   القيد:  مدين  المورد (Payable)              ×
           دائن  Post Dated Cheques Issued     ×      ← الشيك "Issued"، والفاتورة "Paid" (Odoo Community مالوش "In Payment")
   ↓ في تاريخ الشيك البنك بيصرفه
كشف البنك ← Reconcile مع سطر الـ PDC
           مدين  Post Dated Cheques Issued     ×
           دائن  البنك                          ×      ← الشيك "Cleared"، والفاتورة "Paid"
   أو البنك رفضه ← زرار "Cheque Bounced" + السبب
           القيد بيتلغي، والفاتورة ترجع "Not Paid"، والسبب بيتكتب على الدفعة والفاتورة ← الشيك "Bounced"
```

| # | القاعدة | الحالة |
|---|---|---|
| P1 | Payment Method جديد **PDC Cheque** على كل Bank journal، للدفع للموردين بس | ✅ |
| P2 | حساب **Post Dated Cheques Issued** (`201020`، Current Liabilities، Reconcile) بيتعمل لوحده لكل شركة. الشيك بيستنى فيه بدل Outstanding Payments | ✅ (الكود 🔵 مع المحاسب، زي باقي الشجرة) |
| P3 | **رقم الشيك** و **تاريخ الشيك** لازم قبل الـ Confirm، في Register Payment وفي الدفعة نفسها | ✅ |
| P4 | نفس رقم الشيك مايتكررش على نفس البنك، إلا لو الأول Bounced | ✅ |
| P5 | **Cleared** = سطر الـ PDC اتطابق (Reconcile) مع كشف البنك. Odoo نفسه بيكتب على الدفعة "Paid" بدري، فالحالة دي لوحدها ("Cheque Status") | ✅ |
| P6 | **Cheque Bounced** للشيك الـ Issued بس (مش الـ Cleared)، بسبب | ✅ |
| P7 | قايمة **Vendors › PDC Cheques**: تاريخ الشيك، الرقم، المورد، البنك، المبلغ، الحالة. فلاتر: Issued، Cheque Date Passed، Due in 7 Days، Cleared، Bounced. Group by الحالة أو المورد أو الشهر | ✅ |

| P8 | الفاتورة اللي اتدفعت بشيك PDC لسه ماتصرفش بتبقى **In Payment** مش Paid، ولما الشيك يتصرف بتبقى Paid. ده للـ PDC بس، وباقي الدفعات زي Odoo Community | ✅ |
| P9 | رقم الشيك بيتكتب في وصف القيد ("PDC Cheque - Cheque 000123")، علشان كشف البنك يلاقيه لوحده (§4 R1) | ✅ |

## 3. حقوق الملكية (Capital، Share، Profit)
الشجرة كان فيها حساب واحد بس: `999999 Undistributed Profits/Losses`. اتضاف على شكل شجرة Focus (Capital In Paid، Partner Paid، Reserves & Surplus، Profit/Loss):

| الكود | الحساب | النوع |
|---|---|---|
| 301001 | Share Capital | Equity |
| 302001 | Partners' Current Accounts | Equity |
| 303001 | Statutory Reserve | Equity |
| 304001 | Retained Earnings | Equity |
| 305001 | Dividends / Profit Distribution | Equity |
| 999999 | Undistributed Profits/Losses (ربح السنة الحالية، من Odoo) | Current Year Earnings |

- 🔵 الأكواد والاحتياطي القانوني مع المحاسب (شركة Free Zone ممكن ماتحتاجش Statutory Reserve).
- 🔵 لو الشركاء محتاجين حساب جاري لكل شريك، يتعمل حساب فرعي لكل واحد تحت 302.

## 4. التسوية التلقائية ("Safe automatic")
| # | القاعدة | الحالة |
|---|---|---|
| R1 | **كشف البنك**: سطر الكشف بيتسوّى لوحده لما يكون فيه **Perfect Match**: نفس الشريك، ونفس المبلغ بالظبط، ورقم/مرجع موجود في الوصف (OCA `account_reconcile_oca`، موديل "Invoices/Bills Perfect Match"). ده بيشمل شيكات الـ PDC لما البنك يصرفها | ✅ |
| R2 | **كل ليلة 2 الصبح**: الدفعة بتتسوّى مع الفاتورة لما يكون **نفس الشريك ونفس المرجع** (Memo = رقم الفاتورة)، والمبالغ تقفل على صفر من غير Write-off (OCA `account_mass_reconcile`، طريقة "Advanced. Partner and Ref."). على حساب العملاء وحساب الموردين | ✅ |
| R3 | أي حاجة مش أكيدة (مبلغ بس من غير مرجع، فرق مبلغ) **بتفضل للمحاسب** في Reconcile | ✅ |

## 5. Receivables & Payables
- **Customer / Vendor Due List**: كل فاتورة مفتوحة ودفعة مش متسوّية، بتاريخ الاستحقاق وأيام التأخير (OCA `account_due_list` + `account_due_list_days_overdue`)، و Pivot و Graph.
- **Customer / Vendor Balances**: رصيد كل شريك. تختار الشركاء ← **Action › Partner Outstanding Statement** أو **Activity Statement** (OCA `partner_statement`، اتفعّل في Settings).
- **Payments and Due List**: زي ما كانت، اتنقلت هنا.
- **Aged Partner Balance** و **Open Items**: تقارير OCA `account_financial_report` (موجودين كمان في Reporting).

## 6. خارج النطاق
- الشيكات الآجلة **من العملاء**: OCA `account_check_deposit` (Customers › Checks Deposits) وحساب `102013 Post Dated Cheques Received`.
- طباعة الشيك نفسه.
- تذكير (to-do) قبل تاريخ الشيك: ممكن نضيفه بعدين.

## 7. الاختبار (`x4u_account/tests`)
1. القوايم: Assets جوه Accounting، و Products مقفولة، و Bills اسمها Invoices، و PDC Cheques تحت Vendors.
2. فاتورة 1,000 ← PDC ← Issued، والحساب 201020، والفاتورة In Payment، ورقم الشيك في وصف القيد ← Reconcile ← Cleared والفاتورة Paid ← Bounce ممنوع.
3. Bounce ← الدفعة Canceled، والفاتورة Not Paid، والسبب متسجل، ونفس الرقم يتكتب تاني.
4. من غير رقم أو تاريخ ← رسالة. رقم مكرر ← رسالة.
5. Manual Payment زي ما هو.
6. v0.2: Journal Items للـ Accounting Manager، و Petty Cash، و Receivables & Payables فيها 7 قوايم، وحسابات الـ Equity الخمسة، و Statements مفعّلة.
7. R1: سطر كشف بنك "Cheque 000126" بنفس المبلغ والمورد ← الشيك Cleared والفاتورة Paid لوحدهم.
8. R2: فاتورتين بنفس المبلغ ← دفعة بـ Memo = رقم الأولى ← اتسوّت. ودفعة من غير مرجع ← التانية فضلت Not Paid.
9. v0.3: شركة بالدرهم ← 100 USD = 367.25 AED، وسعر واحد بس حتى لو الإعداد اتعمل مرتين. تصحيح الأنواع والاسم. فئة الخدمات ← 500008، وفئة المصروفات ← 400050، واختيار المحاسب مابيتغيرش في الـ upgrade.

## 8. المرحلة 1: مكاسب سريعة (v0.3، 2026-11-07)
المستخدم اختار "Phase 1: quick wins" من مراجعة الحسابات. اتنفّذت في `x4u_account` 18.0.1.2.0.

| # | التعديل | الحالة |
|---|---|---|
| Q1 | **سعر الدولار**: الدرهم مربوط بالدولار عند **3.6725** (المصرف المركزي، من 1997). سعر واحد من 1997-11-01، فأي تاريخ بيتحسب صح. لو حد حط أسعار بنفسه، مابيتغيرش | ✅ |
| Q2 | **أنواع حسابات غلط في `l10n_ae`**: `100103 VAT Receivable` و `202003 VAT Payable` (حسابات تسوية الضريبة مع الـ FTA، مش عميل أو مورد) بقوا Current، و `106009 Acc. Depreciation of Motor Vehicles` بقى Fixed Asset. و `106005` اسمه بقى "Work In Progress". التعديل بيتعمل بس لو الحساب مالوش قيود | ✅ |
| Q3 | **إيراد وتكلفة لكل فئة**: المولدات 500001 / 400001، والمكونات وقطع الغيار **500015 Spare Parts Sales** (جديد) / 400001، والخدمات **500008 Service Income** / 400001، والمصروفات **400050 Others - Office Various Expenses** (مصروف تشغيل مش تكلفة مبيعات). بيتطبق بس لو الفئة لسه على الافتراضي، علشان اختيار المحاسب يفضل | ✅ (🔵 الأكواد مع المحاسب) |
| Q4 | **حساب البنك (IBAN)** على الشركة والـ Bank journal | ⏳ بيانات الشركة: بتتدخل في الداتابيز بس، مش في Git |
| Q5 | **Credit Limit** لكل عميل | ⏳ المبالغ من الإدارة |

## 9. المرحلة 2: المخزون الدائم والتكلفة (v0.4، 2026-11-07)
المستخدم وافق على التصميم واختار الاقتراح في السؤالين (الـ Overhead لحساب لوحده، وتحويل المخزون الموجود ضد 400001). اتنفّذت في `x4u_account` 18.0.1.3.0. ده بيقفل قرار **A1** في [06-accounting.md](../modules/06-accounting.md) (كان Manual Periodic).

- **التقييم**: Automated (Perpetual) + **Anglo-Saxon**، بـ FIFO، على فئات المكونات والمولدات وقطع الغيار. الخدمات والمصروفات زي ما هي. **من v0.12 (§20)**: بالمتوسط (AVCO) بدل FIFO، وتكلفة المبيعات مع التسليم بدل GDNI.
- **ملاحظة**: `106xxx` هي مجموعة الأصول الثابتة (و `106005 Work In Progress` = أصول تحت الإنشاء)، فاتصلّح نوعها كلها (Fixed Asset)، والـ WIP بتاع التصنيع بقى حساب لوحده في `103xxx` (مجموعة المخزون والشحنات).

| الكود | الحساب | الاستخدام |
|---|---|---|
| 103001 | Inventory - Generator Components | المحركات، والـ Alternators، والـ Bodies |
| 103002 | Inventory - Finished Generators | المولدات الجاهزة |
| 103003 | Inventory - Spare Parts | قطع الغيار |
| 103004 | Work In Progress - Production | التصنيع (بيقفل على صفر مع كل MO) |
| 103005 | Goods Delivered Not Invoiced | اتسلّم ولسه مااتفوترش (Reconcile) |
| 201021 | Goods Received Not Invoiced | اتستلم ولسه فاتورة المورد ماجتش (Reconcile) |
| 400072 | Applied Manufacturing Overhead | دائن: الـ 20% اللي اتحمّلت على المولدات، قصاد المصروفات الحقيقية |
| 400036 | Write Off Inventory (موجود) | فروق الجرد والـ Scrap |

القيود:
```
استلام من المورد       مدين 103001 Inventory          / دائن 201021 GRNI
فاتورة المورد          مدين 201021 GRNI + 104041 VAT   / دائن 201002 Payables
صرف المكونات للـ MO     مدين 103004 WIP                / دائن 103001
المولد خلص (+20%)      مدين 103002 (القطع + 20%)       / دائن 103004 (القطع) + 400072 (الـ 20%)
تسليم للعميل           مدين 103005 GDNI               / دائن 103002
فاتورة العميل          مدين 102011 / دائن 500001 + 201017 VAT
                       مدين 400001 COGS               / دائن 103005 GDNI
فروق جرد / Scrap       400036 Write Off Inventory
```
- **التحويل** (S1، المخزون اللي كان موجود): مدين Inventory / دائن 400001، لأن القطع اتسجلت مصروف وقت الشراء أيام الـ Periodic. وفي الـ go-live، مخزون أول المدة بيدخل بالجرد بنفس الطريقة.
  - Odoo بيرفض تغيير التقييم لفئة فيها منتج متقيّم بالسيريال (المولدات، `x4u_job_order` V6) وليه حركات، فالتقييم بالسيريال بيتقفل وقت التحويل ويرجع تاني. ده بيعمل قيدين بيقفلوا على صفر، والسيريال بيفضل بقيمته.
  - على `odoo4u_base` (2026-11-07): `STJ/2026/11/0001` مدين 103002 بـ 40,800 / دائن 400001. المخزون في الميزانية = تقرير المخزون = 40,800، والمولد `MO006` بقيمته.
  - داتابيز جديدة (`create-db.ps1`) بتتعمل Perpetual من الأول، من غير تحويل.
- **S6، الفاتورة قبل التسليم** (اتلقت واتصلّحت 2026-11-07، `x4u_account` 18.0.1.6.1): في دورة 4U، الفاتورة الضريبية بتطلع قبل ما المولد يتصنع. Odoo بيسعّر تكلفة المبيعات وقت الفاتورة، وساعتها قيمة المولد صفر، فمابيسجلش COGS خالص. والتسليم بعد كده بيعمل مدين 103005 / دائن 103002 بس، فالتكلفة كانت هتفضل في GDNI ومش هتوصل للـ P&L، والـ Gross Margin والربحية كانوا هيطلعوا أعلى من الحقيقة.
  - **الحل**: لما سطر البيع يبقى كل اللي اتسلّم منه اتفوتر (والعكس)، اللي فاضل في GDNI للسطر ده بيتنقل لتكلفة المبيعات بالقيمة الحقيقية، **عليه الـ Analytic بتاع الـ Job Order**، والسطور بتتقفل (Reconcile). القيد: مدين 400001 COGS / دائن 103005 GDNI، في journal المخزون، اسمه "Cost of sales S0xx - المولد".
  - بيشتغل بعد كل تسليم وبعد كل فاتورة. ولو التسليم جه الأول، Odoo بيسجل التكلفة الصح بنفسه، فمفيش قيد زيادة.
  - لو السطر فيه أكتر من وحدة واتسلّم جزء، التكلفة بتتسجل لما يكمل التسليم.
  - اتجرّب (`x4u_job_order` T20): فاتورة الأول ← تصنيع ← تسليم: COGS = 2,160 (القطع 1,800 + 20%)، و GDNI = صفر، وربح الـ Job = 7,840.
- 🔵 للمحاسب: الأكواد.

## 10. Landed Costs: الشحن والتأمين والتخليص والجمارك في تكلفة المخزون (v0.5، 2026-11-07)
المستخدم وافق على التصميم، والتوزيع بالقيمة. اتنفّذت في `x4u_account` 18.0.1.4.0 (Odoo `stock_landed_costs`). ده بيقفل **M3** من مراجعة الحسابات.

| المنتج | الفئة | حساب التسوية (Clearing) | التوزيع |
|---|---|---|---|
| Freight | Landed Costs / Freight | 103018 Shipment Other Charges | بالقيمة |
| Shipment Insurance | Landed Costs / Insurance | 103016 Shipment Insurance | بالقيمة |
| Clearing & Documentation | Landed Costs / Clearing & Documentation | 103017 Shipments Documentation Charges | بالتساوي على السطور |
| Customs Duty | Landed Costs / Customs Duty | **103021 Customs Duty Clearing** (جديد) | بالقيمة، ومن غير VAT |

الدورة:
```
فاتورة الشاحن / المخلّص   مدين 1030xx Clearing (+ VAT لو فيه) / دائن 201002 الموردين
Create Landed Costs ← تختار الاستلام (Receipt) ← Compute ← Validate
                          مدين 1030xx Inventory              / دائن 1030xx Clearing
```
- كل فئة حساب الـ Expense والـ Stock Input بتوعها هما حساب التسوية، علشان الفاتورة تدخل فيه والـ Landed Cost يطلّع منه، فيقفل على صفر.
- **ضريبة الاستيراد** (5% Reverse Charge) ضريبة مستردة ومش جزء من التكلفة، وبتفضل في `5% R C`.
- لو جزء من البضاعة اتصرف أو اتباع قبل الـ Validate، Odoo بيحمّل نصيبه على التكلفة (COGS) لوحده.
- 🔵 للمحاسب: رصيد حسابات التسوية آخر الشهر = مصاريف اتدفعت ولسه مااتحمّلتش على شحنة، فلازم تتراجع.

## 11. الأصول الثابتة (v0.6، 2026-11-07)
المستخدم وافق على الفئات والأعمار. اتنفّذت في `x4u_account` 18.0.1.5.0 (OCA `account_asset_management`). ده بيقفل **H4** من مراجعة الحسابات.

| الفئة (Profile) | الأصل | مجمع الإهلاك | مصروف الإهلاك | العمر |
|---|---|---|---|---|
| Leasehold Improvements | 106001 | 106006 | 400063 | 5 سنين |
| Furniture & Office Equipment | 106002 | 106007 | 400064 | 5 سنين |
| Computer Hardware & Software | 106003 | 106008 | 400065 | 3 سنين |
| Motor Vehicles | 106004 | 106009 | 400066 | 5 سنين |
| Right-of-Use Assets (IFRS 16) | 100101 | 100102 | 400070 | مدة العقد (الافتراضي 5) |

- قسط ثابت، شهري، بالنسبة والتناسب من تاريخ الشراء، على journal جديد **AST Fixed Assets**.
- **الربط**: كل حساب أصل مربوط بالـ Profile بتاعه، فأي سطر في فاتورة مورد على 106002 مثلًا **بيعمل الأصل لوحده** وقت الـ Confirm.
- قيد الإهلاك الشهري: مدين 4000xx مصروف الإهلاك / دائن 1060xx مجمع الإهلاك. والـ job بتاع OCA "Generate assets" اتشغّل، فالأقساط المستحقة بتتسجل لوحدها.
- 🔵 للمحاسب: الأعمار، والأصول اللي عندكم من قبل كده (تتدخل بتاريخها وقيمتها ومجمع إهلاكها).

## 12. الشيكات الآجلة من العملاء (v0.7، 2026-11-07)
المرحلة 5. المستخدم اختار "Reopen invoice". اتنفّذت في `x4u_account` 18.0.1.6.0 على OCA `account_check_deposit`. ده بيقفل **M4** من مراجعة الحسابات.

| # | الخطوة | القيد |
|---|---|---|
| K1 | Journal **CHK "PDC Received"** (نوعه Bank، وترتيبه بعد البنوك الحقيقية)، والـ Manual بتاعه على `102013 Post Dated Cheques Received` (بقى Reconcile) | — |
| K2 | **استلام الشيك**: من الفاتورة ← Pay ← Journal "PDC Received"، ورقم الشيك وتاريخه **إجباري**. الرقم ممنوع يتكرر لنفس العميل (عملاء تانيين ممكن يبقى عندهم نفس الرقم من بنوك تانية). الحالة **In Hand**، والفاتورة **In Payment** | مدين 102013 / دائن العميل |
| K3 | **الإيداع**: Customers ← **Cheque Deposits** ← Get All Received Checks بيجيب **الشيكات اللي تاريخها جه بس**، والـ Validate بيرفض أي شيك تاريخه بعد يوم الإيداع. الحالة **Deposited**، والفاتورة لسه In Payment | مدين Outstanding Receipts بتاع البنك / دائن 102013 |
| K4 | **سطر لكل شيك** على ناحية البنك (مش سطر واحد بالإجمالي)، عليه رقم الشيك واسم العميل. فكل شيك بيتقفل لوحده مع كشف البنك يوم ما البنك يصرفه ← **Cleared**، والفاتورة **Paid** | كشف البنك: مدين Bank / دائن Outstanding Receipts |
| K5 | **Cheque Bounced**: قبل الإيداع، الدفعة بتتلغي وبتطلع من الإيداع لو لسه Draft. بعد الإيداع، قيد جديد في journal البنك بيرجّع المديونية، والفاتورة **بترجع مفتوحة**، وناحية البنك بتتقفل فمفيش حاجة تستنى كشف | مدين العميل / دائن Outstanding Receipts |

- قايمة **Customers ← PDC Received**: الشيكات بتاريخها، وفلاتر In Hand، و Deposited، و "Cheque Date Passed"، و "Due in 7 Days".
- قايمة PDC Cheques (الموردين) بقت للدفعات الطالعة بس.
- ⏳ شاشة الإيداع (OCA) بتعرض بنوك عليها **رقم حساب (IBAN)** بس، فالإيداع الحقيقي بييجي مع المرحلة 3.

## 13. القفل الشهري والسنة المالية (v0.7، 2026-11-07)
المستخدم اختار "Auto soft + manual" و "Jan - Dec". ده بيقفل **M1**.

| # | القفل | مين / إمتى |
|---|---|---|
| L1 | **Sales و Purchase Lock** لآخر الشهر اللي فات | **أوتوماتيك يوم 10** من كل شهر (job كل يوم، وبيقدّم التاريخ بس، ومابيرجعهوش). أي فاتورة أو bill بتاريخ قديم Odoo بيسجلها في أول يوم مفتوح. اليوم بيتغير من `x4u_account.soft_lock_day` في System Parameters |
| L2 | **Global Lock** (كل القيود) بعد خطوات القفل، و **Tax Lock** بعد كل إقرار VAT، و **Hard Lock** (مابيترجعش) بعد المراجعة | المدير المالي بس: Accounting ← Accounting ← **Lock Dates** (OCA `account_lock_date_update`). Odoo بيرفض الـ Global Lock لو فيه سطور كشف بنك لسه ماتسوّتش |
| L3 | **السنة المالية**: FY 2026 و FY 2027 (يناير–ديسمبر)، والسنين اللي بعد كده بتتعمل لوحدها (OCA `account_fiscal_year_auto_create`) | — |

**خطوات القفل الشهري (المدير المالي)**:
1. كشوف البنوك اتسوّت، والشيكات (PDC Issued و Received) اتراجعت.
2. الإهلاك اتسجل (Assets ← Compute Assets)، والمرتبات والمخصصات اتسجلت.
3. GRNI (201021) و GDNI (103005) وحسابات تسوية الـ Landed Costs اتراجعت.
4. سطر **"Accounts Not in This Report"** في الـ P&L (§14) بصفر.
5. **Global Lock** لآخر الشهر. وبعد إقرار الـ VAT، **Tax Lock**.

## 14. التقارير الإدارية (v0.7، 2026-11-07)
على OCA `mis_builder`، و `mis_template_financial_report`. ده بيقفل **M6**. المكان: Accounting ← Reporting ← MIS Reporting ← **MIS Reports**، وكل تقرير بيطلع PDF و Excel.

| التقرير | الأعمدة | المحتوى |
|---|---|---|
| **4U Management P&L** | This Month، Last Month، Year to Date، Last Year | المبيعات (مولدات 500001، قطع غيار 500015، خدمات 500008، أخرى) ← تكلفة المبيعات ← **Gross Profit و Gross Margin %** ← المصروفات في 11 مجموعة (الموظفين، المقر، الاتصالات، السفر، الأتعاب والرخص، الإعلان، السيارات، الإدارية، البنك، المخصصات، والـ Overhead اللي اتحمّل على المولدات 400072) ← **EBITDA** ← الإهلاك ← **Operating Profit** ← إيرادات ومصروفات أخرى ← الضريبة ← **Net Profit و Net Margin %** |
| **4U P&L - Last 6 Months** | آخر 6 شهور، كل شهر لوحده، والإجمالي | نفس الـ P&L |
| **4U Cash & Working Capital** | النهارده، آخر الشهر اللي فات، آخر السنة اللي فاتت | البنك والكاش، و PDC Received، والعملاء، والمخزون، والموردين، و PDC Issued، و GRNI ← **Working Capital**، و **"الكاش بعد ما كل الشيكات تتصرف"** |
| **4U Balance Sheet** | نفس الأعمدة | قالب OCA بأنواع الحسابات |

- كل سطر ممكن يتفتح لحد الحسابات وبعدين القيود (drill-down).
- **"Accounts Not in This Report (must be 0)"**: أي حساب P&L جديد مش في المجموعات بيبان هنا، فالتقرير مابيخبيش حاجة.
- المجموعات بالأكواد الحالية (`l10n_ae`) في `data/mis_report_data.xml`. 🔵 لما شجرة الحسابات الجديدة تتعمل (docs/modules/06-accounting.md §5)، المجموعات بتتغير هناك. والمحاسب ممكن يعمل نسخة (Duplicate) ويعدّل عليها من الشاشة.

## 15. الربحية لكل Job Order (v0.7، 2026-11-07)
المستخدم اختار "Each Job Order". اتنفّذت في `x4u_job_order` 18.0.1.5.0. ده بيقفل **M2**.

- كل Job Order (MO001) ليه **Analytic Account** لوحده (الكود = رقم الـ Job Order، والاسم = العميل) في plan **"Job Orders"**.
- الـ Analytic بيتحط على **سطر البيع** بتاع المولد، ومن هناك بيروح للفاتورة (الإيراد)، وللدفعة المقدمة، ولـ **تكلفة المبيعات** (Anglo-Saxon). لو سطر واحد فيه مولدين، بيتقسم 50/50.
- مصاريف الـ Job المباشرة (نقل، ونش، تركيب، مقاول) بتتحط على سطر الـ bill بالـ Analytic بتاعه (عمود Analytic بقى ظاهر).
- **مش** على قطع المخزون: القطع بتدخل المخزون وبعدين في قيمة المولد، فبتوصل للربحية مع تكلفة المبيعات من غير تكرار.
- Accounting ← Reporting ← **Job Profitability** (Pivot: لكل Job Order الإيراد والتكلفة بالحساب، والإجمالي = الربح)، وزرار **Margin** على الـ Job Order.
- الـ Job Orders اللي كانت موجودة خدت الـ Analytic بتاعها وقت الـ upgrade، هي وسطور فواتيرها وتكلفة مبيعاتها.

## 16. قايمة Reporting كاملة (v0.8، 2026-11-18) ✅
طلب المستخدم: "عاوز قائمة الـ reporting في الحسابات تضمن كل التابات دي وتشتغل بشكل احترافي". الصور من سيستم تاني متثبت عليه موديولين تقارير، فيها تقارير متكررة. المستخدم اختار: **مترتبة من غير تكرار** (نفس المجموعات والأسماء، كل تقرير مرة واحدة)، و**الـ Excel يفتح الشاشة وتدوس Export XLSX**، و**MIS Budgets**. كله على Odoo Community و OCA من الـ repos المتثبتة (مفيش pin جديد).

### 16.1 القايمة: Accounting ← Reporting
| المجموعة | التقرير | بيشتغل بإيه |
|---|---|---|
| **Generic Statements** | Profit and Loss | 4U Management P&L (MIS)، بيفتح على طول |
| | Balance Sheet | 4U Balance Sheet (MIS) |
| | Cash Flow Statement | **جديد**: 4U Cash Flow Statement (MIS، الطريقة غير المباشرة، R1) |
| **Daily Reports** | Bank Book | General Ledger (OCA) على حسابات البنك (journals نوع Bank، من غير PDC Received) |
| | Cash Book | General Ledger على حسابات الكاش (journals نوع Cash) |
| | Day Book | Journal Ledger (OCA) على النهارده، كل الـ journals |
| **Partner Reports** | Partner Ledger | General Ledger على حسابات العملاء والموردين، متجمّع بالعميل / المورد |
| | Aged Partner Balance | OCA |
| | Open Items | OCA |
| **Management** | Invoice Analysis | Odoo |
| | Budgets | **جديد**: OCA `mis_builder_budget`، Budget لكل حساب ولكل فترة (R2) |
| | Assets | `account_asset_management`: قايمة الأصول |
| | Assets Analysis | `account_asset_management` (Pivot) |
| | Analytic Report، Audit Trail، Job Profitability | زي ما هم |
| **Audit Reports** | General Ledger | OCA |
| | Trial Balance | OCA |
| | Journals Audit | Journal Ledger (OCA) |
| | Tax Report | VAT Report (OCA) |
| | Tax Details Report | **جديد**: OCA `account_tax_balance`: لكل ضريبة الأساس والضريبة، وتفتح لحد القيود |
| **Financial Reports** | Financial Statement | القوايم المالية بتاعة 4U (MIS): تختار واحدة وتشوفها أو تطبعها PDF / Excel |
| | Assets Schedule | Financial Assets report (`account_asset_management`، Excel) |
| **Excel Reports** | Accounts Receivable (Excel) | Open Items على حسابات العملاء ← Export XLSX |
| | Accounts Payable (Excel) | Open Items على حسابات الموردين ← Export XLSX |
| | Trial Balance (Excel) | Trial Balance ← Export XLSX |
| | Balance Sheet (Excel) | 4U Balance Sheet ← Export |
| | Profit / Loss (Excel) | 4U Management P&L ← Export |
| **My Dashboard** | | My Dashboard بتاع Odoo (أي تقرير يتضاف له بـ "Add to my dashboard") |
| **MIS Reporting** | MIS Reports، Last Reports Generated | OCA |

- مجموعة **OCA accounting reports** و **Financial Assets** و **Taxes Balance** بتاعة OCA بتتشال من القايمة، لأن تقاريرهم اتوزعت فوق. و **Budgets (by KPIs)** بتاعة OCA بتستخبى (Budgets بالحساب هي المستعملة).
- كل تقرير OCA بيتفتح شاشة فيها الفترة والفلاتر، وفيها **View** (على الشاشة)، و **Export PDF**، و **Export XLSX**. وتقارير MIS بتتفتح على طول، وفيها **Print** و **Export**، وكل رقم بيتفتح لحد القيود.
- الصلاحيات: المحاسب، و Accounting Manager، والمدير العام، زي تقارير OCA.

### 16.2 القواعد
| # | القاعدة | الحالة |
|---|---|---|
| R1 | **4U Cash Flow Statement** (الطريقة غير المباشرة، بأنواع الحسابات، فبيمشي مع أي حساب جديد): صافي الربح، + الإهلاك، ± التغير في العملاء، والمخزون، والأصول المتداولة التانية، والموردين، والالتزامات المتداولة التانية ← **Operating**؛ شراء الأصول الثابتة ← **Investing**؛ القروض، ورأس المال وحقوق الملكية ← **Financing**؛ صافي التغير في الكاش، والكاش أول الفترة وآخرها، وسطر **"Check (must be 0)"**. الأعمدة: This Month، Year to Date، Last Year. ملحوظة: `mis_builder_cash_flow` بتاع OCA مش Cash Flow Statement، ده توقع للكاش من تواريخ الاستحقاق، فماستعملناهوش | ✅ |
| R2 | **Budgets**: المحاسب يعمل Budget بالحساب والفترة (شهر أو ربع سنة) من Management ← Budgets. وتقرير **4U P&L vs Budget** (Year to Date: Actual، Budget، Variance) بيتعمل على أول Budget للسنة الحالية | ✅ المستخدم |
| R3 | **Bank Book / Cash Book / Partner Ledger / AR / AP (Excel)** بيفتحوا شاشة OCA بالحسابات متحطة (من الـ journals وأنواع الحسابات وقت الفتح، فأي بنك جديد بيدخل لوحده). والفترة وكل الفلاتر تتغير قبل View أو Export | ✅ المستخدم |

### 16.3 الـ upgrade
- `x4u_account` 18.0.1.7.0 بيعتمد على `mis_builder_budget` و `account_tax_balance` (OCA، من `mis-builder` و `account-financial-reporting` المتثبتين).
- backup لـ `odoo4u_base` الأول، وتجربة على نسخة، وبعدين upgrade.

### 16.4 Tests
| # | الاختبار |
|---|---|
| T1 | القايمة: كل الأسماء في المجموعات بتاعتها، ومفيش "OCA accounting reports" |
| T2 | Bank Book بيفتح General Ledger على حسابات البنك بس، و Cash Book على الكاش، و Partner Ledger متجمّع بالعميل على العملاء والموردين، و AR (Excel) على العملاء بس |
| T3 | Cash Flow Statement: فاتورة بيع ودفعتها، وشراء أصل، وقرض: Check = 0، وصافي التغير = حركة البنك |

## 17. الـ P&L شهر بشهر (v0.9، 2026-11-19) ✅
| # | القاعدة | الحالة |
|---|---|---|
| M1 | **4U Monthly P&L YYYY**: نفس بنود 4U Management P&L (المبيعات بأنواعها، وتكلفة المبيعات، و Gross Profit، والمصروفات في مجموعاتها وكل حساب جواها: مرتبات، وإيجار، وكهرباء…، والـ Overhead اللي اتحمّل على المولدات، و EBITDA، والإهلاك، و **Net Profit**)، بعمود لكل شهر من يناير لديسمبر، وعمود **Total**. وكل رقم بيتفتح لحد القيود | ✅ المستخدم |
| M2 | **فين**: Reporting ← Generic Statements ← **Monthly Profit and Loss** (بيفتح السنة الحالية)، وكل سنة ليها تقرير بيتعمل لوحده أول ما السنة تبدأ (cron شهري، أو أول مرة تفتحه) | ✅ |
| M3 | **الـ Overhead**: سطر "Overhead applied" (400072، دائن) في المصروفات بيتقابل مع المصروفات الحقيقية (مرتبات العمال، والكهرباء، والنقل)، فالمحاسب يشوف كل شهر النسبة مغطية المصروفات ولا لأ | ✅ |

| # | الاختبار |
|---|---|
| T4 | Monthly P&L: 12 عمود + Total للسنة الحالية، بيتعمل مرة واحدة، والقيد في مارس بيظهر في عمود مارس والإجمالي |

## 18. سعر الإسترليني كل يوم (v0.10، 2026-11-21) ✅
أسعار Perkins بالإسترليني، والسعر لازم يبقى السعر العالمي لايف ويتحول لدرهم (المستخدم: "مظبوط علي حسب السعر العالمي لايف يتحول لدرهم"، و "حمله").

| # | القاعدة | الحالة |
|---|---|---|
| G1 | OCA **currency_rate_update** 18.0.1.0.1 (OCA/currency، 18.0 @ e7d64f8، 2026-11-11). بيجيب الأسعار من **البنك المركزي الأوروبي (ECB)** كل يوم (cron "Currency Rates Update (OCA) daily") | ✅ |
| G2 | الـ ECB مافيهوش درهم. فـ 4U عندها مصدر خاص **"ECB via the USD peg (AED)"**: الإسترليني قصاد الدولار من الـ ECB، وبعدين الدولار بالربط **3.6725** (§8 Q1). الدولار نفسه مابيتغيرش، فضل على 3.6725 | ✅ |
| G3 | العملات: **GBP** بس. المحاسب يزود أي عملة تانية عند الـ ECB (EUR مثلا) من Accounting ← Configuration ← **Currency Rates Providers** | ✅ |
| G4 | الـ ECB بينزّل السعر في أيام الشغل حوالي الساعة 4 العصر بتوقيت أوروبا. يوم الإجازة Odoo بياخد آخر سعر قبله. لو الـ ECB وقع، المصدر بيكتب الغلط في الـ chatter بتاعه وبيحاول تاني اليوم اللي بعده | ✅ |

| # | الاختبار |
|---|---|
| T5 | ملف ECB تجريبي (1 EUR = 1.15 USD = 0.88 GBP): 100 GBP = 479.93 درهم، 100 USD فضلت 367.25، ومافيش سعر EUR أو USD اتكتب. المصدر بيتعمل مرة واحدة |

## 19. شجرة حسابات Focus (v0.11، 2026-11-24)
الفريق كان شغال على **Focus** (Focus Softnet). الشركتين، 4U و ATA SAIF ZONE، ليهم **نفس الشجرة**. المستخدم بعت شجرة ATA وميزان المراجعة ودفتر الأستاذ لحد 30-09-2026 كمثال (الملفات في `private/`، ومابتروحش Git). واختار **"The Odoo way"**: العملاء والموردين partners، والموظف على السطر.

| # | القاعدة | الحالة |
|---|---|---|
| F1 | **المجموعات** = شجرة Focus بالترتيب: 1 ASSETS (11 VAT ACCOUNT، 12 HOLD، 13 CURRENT ASSETS: 1311 CASH & Petty Cash، 1312 BANK، 132 PDC Receivables، 133 Customers، 134 INVENTORY، 135 DEPOSIT، 136 ADVANCE : EMPLOYEE، 137 Prepayments، 14 FIXED ASSETS)، 2 LIABILITIES (211 Suppliers، 212 Accrued - EXP، 213 Gratuity، 214 PDCP، 215 Employee Accrued، 22 LOANS، 23 Paid By Partner، 24 OWNERSHIP)، 4 Revenue (41 Income، 42 Cost Of Project)، 5 General EXP. (51 Salaries، 52 Visa Exp.، 53 Other Admin EXP.)، 9 Control Accounts (99 حسابات Odoo). الكود 6 أرقام: المجموعة وبعدها رقم الحساب | ✅ |
| F2 | **نفس الكود في الشركتين** (`x4u_account/focus_chart.py`). حساب شخص واحد (عهدة، جاري شريك) المحاسب بيضيفه في الأكواد الفاضية بتاعة مجموعته (1311xx، 2400xx) | ✅ |
| F3 | **"The Odoo way"**: العملاء على 133001 Customers، والموردين على 211001 Suppliers (كل واحد partner، فالـ aging والكشوف شغالة). سلف الموظفين 136001، والمرتبات 510001، والمرتبات المستحقة 215003، والموظف على السطر. الأصول الثابتة حساب لكل فئة، ومجمع إهلاك لكل فئة (14009x)، وكل أصل ليه كارت | ✅ |
| F4 | **التحويل**: كل حساب l10n_ae ليه مقابل في الشجرة بياخد كود Focus واسمه، والقيود والـ journals والإعدادات بتفضل زي ما هي (مثلا 102011 ← 133001، 201021 GRNI ← 212006، 103001 ← 134004، 400072 ← 530082). اللي ناقص بيتعمل. وحساب ليه كود Focus بالفعل مابيتغيرش (بتاع المحاسب) | ✅ |
| F5 | **التنضيف**: حسابات l10n_ae اللي برا الشجرة ومش مستخدمة في أي حاجة (قيد، journal، ضريبة، إعداد) بتتمسح. والمستخدم منها بيروح مجموعة 99 | ✅ |
| F6 | **التقارير**: 4U Management P&L، و Cash & Working Capital، و Cash Flow على أكواد الشجرة. وقوايم Generic Statements بتعرض **الشركة المختارة فوق**، مش الشركة اللي ثبتت الموديول | ✅ |
| F7 | **Profit/Loss A/C** (900002) = أرباح محتجزة (Odoo: current year earnings) | ✅ |
| F8 | **الـ Balance Sheet** بيتوزن في كل عمود: "Today" و "End of Last Month" بقوا من أول السنة (Year to date)، فربح السنة لحد التاريخ ده داخل. قبل كده كان بيحسب ربح يوم واحد أو شهر واحد، فالأصول ماكانتش بتساوي الالتزامات وحقوق الملكية (اتلقطت في اختبار التقارير على داتا التدريب، 2026-11-24) | ✅ |

**ATA في داتابيز التدريب** (2026-11-24): شجرة Focus، و 769 partner، وأرصدة أول المدة يوم 01-01-2026، و 889 قيد من Focus (يناير–سبتمبر). ميزان المراجعة بتاع Odoo يوم 30-09-2026 = ميزان Focus، حساب حساب وعميل عميل. فرقين بس، الاتنين من Focus نفسه: (1) SALES OTHERS بـ 3,500 (فاتورة ATA/034) موجود في دفتر الأستاذ ومش في الميزان، وأرصدة أول المدة مش متوازنة بنفس المبلغ (900099). (2) Accm Depreciation اتنقل من الالتزامات للأصول الثابتة. السكريبتات في `private/ata/` (فيها بيانات الشركة).

| # | الاختبار |
|---|---|
| T7 | Balance Sheet: قيد بيع في السنة دي، والأصول = الالتزامات + حقوق الملكية في كل عمود، وربح السنة فيه |
| T6 | بعد الـ setup: مجموعات الشجرة كلها، وكل حساب بيستعمله الموديول بكود Focus، ومفيش 102011 / 201002 / 103001 / 201021 / 999999، والعملاء تحت Customers ← CURRENT ASSETS، و 900002 نوعه equity_unaffected، و PDCP 214001، والـ P&L مش مربوط بشركة |

## 20. Phase 1 بعد الـ UAT: تقييم المخزون والتصنيع والسيريال (v0.12، 2026-11-24) ✅
المحاسبين جرّبوا دورة كاملة على الـ **pilot** (شراء ← تصنيع ← بيع) ولقوا إن الاستلام بيروح على **COGS** على طول، والـ MO بيحرّك الكميات من غير فلوس، والسيريال مش ظاهر. السبب اتلقى في الداتا: المنتجات الـ 3 اللي اتعملت للتجربة (`ckd 100kva cummins`، و `canopy parts 100kva cummins`، و `CUMMINS READY 100KVA`) اتسجلت في فئة **All**. الفئة دي Periodic، فـ: فاتورة المورد راحت 150,000 على Cost of Goods Sold، والـ MO ماعملش قيد، ومفيش سيريال (Tracking: None). الفئات بتاعة 4U نفسها كانت متظبطة صح (اتأكدت على نسخة التدريب: الاستلام مدين 134004 / دائن 212006).

القرارات: ATA برا الموضوع دلوقتي (المستخدم: "سيبك من ال ATA خالص دلوقت"). سيريال الدينامو مافيش فيه تغيير.

| # | القاعدة | الحالة |
|---|---|---|
| P1 | **منتج مخزون في فئة مخزون بس**: أي منتج عليه Track Inventory لازم فئته تكون Automated (Engines، CKD، Genset Bodies، Alternators، Generator Components، Generators، Spare Parts). في All أو Saleable أو Expenses أو Services، Odoo بيرفض الحفظ وبيقول الفئات المسموحة. ده على الشركات اللي فيها Anglo-Saxon بس (4U) | ✅ |
| P1 | **السعر بالمتوسط (AVCO)**: الخامة بتدخل بسعر شرايها من المورد، وسعر المنتج العام = المتوسط المرجّح للي في المخزن. الماتور والـ CKD والـ Canopy والمولد كل سيريال بتكلفته هو (Lot Valuation)، والمنتج بيعرض متوسط السيريالات اللي في المخزن. المولد قيمته في المخزن = تكلفة تجميعه (سيريالات قطعه بسعر شرايها + الـ Overhead)، وسعر البيع بييجي من عرض السعر بتاع السيلز، مش من المخزن (IAS 2: المخزون بالتكلفة) | ✅ |
| P1 | **التحويل من FIFO** على داتابيز فيها مخزون: الطريقة بس اللي بتتغير، وكل سيريال ومنتج سعره = قيمته ÷ كميته. مفيش قيد ومفيش إعادة تقييم، لأن القيمة هي هي | ✅ |
| P2 | **تكلفة المبيعات مع التسليم** (طلب المحاسبين): التسليم مدين 421001 Cost of Sales / دائن المخزون، وعليه الـ Analytic بتاع الـ Job Order (ربحية الأوردر). الفاتورة فيها الإيراد والضريبة بس. حساب الـ Stock Output للفئة = حساب تكلفة المبيعات بتاعها، و GDNI (134006) مابقاش بيتستعمل | ✅ |
| P2 | **اللي كان فاضل في GDNI** وقت التحويل بيروح لتكلفة المبيعات، لكل منتج وسطر بيع: اتسلّم ومااتفوترش ← تكلفة دلوقتي، اتفوتر ومااتسلّمش ← تكلفة الفاتورة بترجع والتسليم بيسجلها | ✅ |
| P3 | **السيريال ظاهر**: على المولدات كمان (فئة Generators = سيريال إجباري، زي الماتور والـ CKD والـ Body)، وفي اسم كل قيد مخزون ("... - SN E-1001")، وعمود **Serial Numbers** في ليستة الـ Receipts والـ Deliveries (والبحث بيه)، وعمود Generator Serial في ليستة الـ MO، وعلى الـ Delivery Slip | ✅ |

القيود دلوقتي (مثال: خامات 66,000، Overhead 20%):
```
استلام من المورد        مدين 134004 Stock - Raw Material 66,000   / دائن 212006 GRNI 66,000
فاتورة المورد           مدين 212006 GRNI + 110xxx VAT In           / دائن 211001 Suppliers
تصنيع: صرف الخامات      مدين 134002 WIP 66,000                     / دائن 134004 66,000
تصنيع: المولد خلص       مدين 134001 Stock - Finished Goods 79,200  / دائن 134002 WIP 66,000 + 530082 Overhead Applied 13,200
تسليم للعميل            مدين 421001 Cost of Sales 79,200 (Analytic) / دائن 134001 79,200
فاتورة العميل           مدين 133001 Customers                      / دائن 410002 Sales Generators + VAT Out
```

| # | الاختبار |
|---|---|
| T8 | منتج مخزون في All بيترفض (إنشاء، أو Track Inventory، أو تغيير الفئة)، والـ Consumable العادي في All مسموح |
| T9 | دينامو مرتين بـ 1,000 و 1,200: السعر 1,100. ماتورين بـ 1,000 و 1,400: كل سيريال بسعره، والمنتج 1,200 |
| T10 | فئة FIFO فيها سيريالين بـ 500 و 700: بعد التحويل AVCO، نفس الـ layers، والسيريالات 500 و 700، والمنتج 600 |
| T11 | دورة كاملة: الاستلام عليه السيريال في اسم القيد، والتسليم مدين Cost of Sales / دائن Finished Goods، والفاتورة من غير سطور COGS، ومفيش GDNI. ورصيد GDNI قديم بيروح لتكلفة المبيعات |

سكريبت الـ UAT للمحاسبين: [docs/uat/phase1-inventory-accounting.md](../uat/phase1-inventory-accounting.md).

## 21. Phase 3 بعد الـ UAT: الترقيم، والـ TRN، والـ VAT 5% (v0.13، 2026-11-25) ✅
من خطة الـ UAT (Phase 3: Invoicing Sequences, VAT 5%, Print Actions & Master Data). طباعة الـ PO في [x4u_purchase §9](x4u_purchase.md).

| # | القاعدة | الحالة |
|---|---|---|
| N1 | **ترقيم فواتير الموردين** زي فواتير العملاء: `4U-BILL-2026-0001`، وإشعار المورد الدائن `4U-VCN-2026-0001`. بيبدأ من الأول كل سنة (السنة جوه الرقم). فاتورة العميل `4U-INV-2026-0001` والـ Credit Note `4U-CN-2026-0001` زي ما هما (06-accounting.md §3). الـ Bills اللي اترقّمت قبل كده بترقيم Odoo (`BILL/2026/11/00001`) بتفضل بأرقامها، واللي بعدها بيبدأ `4U-BILL-2026-0001`. من الـ Document Prefix على الشركة (`x4u_setup_base`)، فـ ATA بتاخد `ATA-BILL-…` | ✅ |
| V1 | **الـ TRN فوق** في كارت العميل والمورد (اسمه **TRN**)، وعمود TRN في الليستة، والبحث بيه، وفلتر "VAT Registered without TRN". لجهة في الإمارات لازم يكون **15 رقم** (المسافات والشرط مسموحة وقت الكتابة)، وإلا الحفظ بيترفض. المورد الأجنبي رقمه الضريبي بشكله هو. ولو نفس الـ TRN متسجل لجهة تانية، Odoo بيحذّر (موجود في Odoo) | ✅ |
| V2 | **VAT Registered (UAE)**: خانة جديدة على الكارت، بتتعلم لوحدها لما جهة في الإمارات يبقى عليها TRN، وتتعلم باليد لشركة مسجلة لسه رقمها ماوصلش. الـ contact بياخدها من الشركة بتاعته. **وقت الـ Confirm** (فاتورة، أو Bill، أو Credit Note) لجهة VAT Registered من غير TRN بيترفض: "… is VAT registered but has no TRN". الفرد والعميل الأجنبي والمورد الأجنبي من غير TRN عادي. على الشركات اللي في الإمارات بس | ✅ |
| V3 | **TRN على المطبوع**: الفاتورة الضريبية والـ Bill بيطبعوا "TRN: …" بدل "Tax ID: …" (اسم الرقم الضريبي للإمارات في Odoo بقى TRN) | ✅ |
| V4 | **VAT 5% في حسابين منفصلين**: ضريبة المبيعات على `110002 VAT OUT` (دائن)، وضريبة المشتريات على `110003 VAT IN` (مدين). ده من شجرة Focus (§19)، والـ test بيتأكد منه | ✅ |

القيود (فاتورة 1,000 + 5%):
```
فاتورة العميل    مدين 133001 Customers 1,050  / دائن 410xxx Sales 1,000 + 110002 VAT OUT 50
فاتورة المورد    مدين 212006 GRNI (أو المصروف) 1,000 + 110003 VAT IN 50  / دائن 211001 Suppliers 1,050
```

| # | الاختبار |
|---|---|
| T12 | TRN لجهة في الإمارات: 15 رقم بيعدّي ("100 1234 5670 0003")، و "12345" بيترفض، والـ VAT Registered بيتعلم لوحده. المورد الإنجليزي "GB123456789" عادي ومش Registered. الإمارات اسم رقمها TRN |
| T13 | شركة VAT Registered من غير TRN: الفاتورة والـ Bill للـ contact بتاعها بيترفضوا وقت الـ Confirm، وبعد الـ TRN بيعدّوا. الفرد من غير TRN بيعدّي |
| T14 | الفاتورة بضريبة المبيعات 5%: 50 دائن على 110002. والـ Bill بضريبة المشتريات 5%: 50 مدين على 110003 |
| T15 (`x4u_setup_4u`) | Bill و Bill ورا بعض: `4U-BILL-<السنة>-0001` و `0002`، في journal فيه Bill قديم بترقيم Odoo (بيفضل برقمه)، وإشعار المورد `4U-VCN-<السنة>-0001` |

سكربت الـ UAT: [docs/uat/phase3-numbering-vat.md](../uat/phase3-numbering-vat.md).

## 22. Phase 4 بعد الـ UAT: الـ General Ledger والـ Partner Ledger وتجربة كل role (v0.14، 2026-11-25) ✅
من خطة الـ UAT (Phase 4: General Ledger Reporting & Role-Based UAT Setup). التقارير دي كلها شاشة OCA واحدة (`account_financial_report` General Ledger): **General Ledger**، و **Partner / Customer / Vendor Ledger**، و **Bank Book**، و **Cash Book** (الـ Petty Cash). فالتعديل بيوصل لهم كلهم، في الشاشة والـ PDF والـ Excel، من غير ما نلمس كود OCA.

| # | القاعدة | الحالة |
|---|---|---|
| G1 | **عمود Counterpart** (الحساب المقابل) بعد Partner: الحساب اللي على الناحية التانية من القيد. يعني الـ 2,000 اللي خرجت من الـ Petty Cash بيبان جنبها إنها راحت على `530046 Petrol`. لو أكتر من حساب: الأكبر مبلغ الأول، ولحد 3 حسابات وبعدها "+N". موجود كمان كعمود في **Journal Items** (بيتشال من Optional columns) | ✅ |
| G2 | **Dr / Cr بدل السالب**: كل رصيد (الافتتاحي، والجاري، والختامي) بيتكتب `2,000.00 AED Cr` أو `Dr` بدل `-2,000.00`. في الـ Excel الرقم بيفضل رقم (الجمع شغال) والشكل بس `Dr` / `Cr` | ✅ |
| G3 | **الضغط على أي سطر يفتح المستند**: التاريخ، أو الوصف، أو المبلغ، كله بيفتح **القيد نفسه** (الفاتورة أو الـ Bill أو الـ Journal Entry)، مش سطر الـ Journal Item لوحده زي Odoo. ورقم القيد والحساب والشريك والـ journal بيفتحوا نفسهم زي الأول. شغال في كل تقارير OCA (General Ledger، Open Items، Aged، Journal Ledger…). ضغطة واحدة تكفي | ✅ |
| G4 | **العميل اللي هو مورد كمان**: الـ Partner Ledger مقسوم بالحساب (133001 Customers لوحده و 211001 Suppliers لوحده، وتحت كل واحد الشركاء). وجديد في Accounting ← Reporting ← Partner Reports: **Customer Ledger** (الذمم المدينة بس) و **Vendor Ledger** (الذمم الدائنة بس) | ✅ |
| G5 | **تجربة كل role**: مستخدم تجربة لكل role (`scripts/dev-users.ps1`، من غير باسورد)، وtest لكل واحد من الأربعة: **Purchasing Officer** (RFQ و PO والطباعة، مفيش Accounting ولا تعديل تصنيع)، و **Storekeeper** (يستلم ويركّب الـ Delivery Note ويسلّم، مايشتريش ومايفوترش)، و **Operation Manager** (يعمل الـ MO ويخلّصه ويصرف الخامات)، و **Accountant** (الفواتير والـ Bills، والـ Receipts قراءة، والتقارير، مايبيعش ومايشتريش). الـ Purchasing بيستلم كمان بشرط السيريال (قرار Phase 2) | ✅ |

| # | الاختبار |
|---|---|
| T16 | قيد Petty Cash: 2,000 Fuel / Petty Cash. سطر الـ Petty Cash الحساب المقابل بتاعه الـ Fuel، والعكس |
| T17 | الـ Cash Book (HTML): عمود Counterpart فيه الـ Fuel، و `2,000.00 … Cr`، ومفيش `-2,000.00` |
| T18 | الـ Excel: عمود Counterpart، وشكل الرقم `#,##0.00 "Dr";#,##0.00 "Cr"` |
| T19 | Customer Ledger فيه حسابات الذمم المدينة بس، و Vendor Ledger الدائنة بس، والاتنين مقسومين بالشركاء |
| T20 (`x4u_roles`) | الأربع roles: كل واحد يقدر يعمل شغله ومايقدرش يعمل شغل غيره |
| يدوي (Playwright) | Cash Book ← الضغط على التاريخ وعلى المبلغ بيفتح `account.move` بتاع القيد، ومفيش أخطاء JS |

- 🟡 **Purchasing يقدر يعمل Bill**: Odoo بيدّي المشتريات زرار **Create Bill** على الـ PO. ومن Phase 2، فاتورة المورد شغل المحاسب. نقفلها على المشتريات؟

سكربت الـ UAT: [docs/uat/phase4-ledgers-roles.md](../uat/phase4-ledgers-roles.md).

## 23. Stock Value: قيمة المخزن قصاد الدفاتر (v0.15، 2026-11-28) ✅
تقارير Odoo (Stock و Valuation) مافيهاش تكلفة الوحدة، ومش متجمعة بالفئة. والمراجعة على الـ pilot: المخزن فيه CKD واحد (سيريال 12) بـ 5,240,000 = رصيد 134004 بالفلس.

| # | القاعدة | الحالة |
|---|---|---|
| V1 | **Inventory ← Reporting ← Stock Value** (و Accounting ← Reporting ← Management ← Stock Value): تاريخ (الافتراضي النهارده، أو آخر الشهر مثلًا) ← **View** أو **Export Excel** | ✅ |
| V2 | **المحتوى**: كل صنف بالكمية، و **متوسط تكلفة الوحدة**، و **إجمالي القيمة**، و **عدد السيريالات**. **Products by Category**: متجمع بالفئة وإجمالي كل فئة، والإجمالي تحت. الضغط على الصنف بيفتح سيريالاته، كل سيريال بتكلفته الفعلية (الماتور، والـ CKD، والـ Body، والمولد). والصنف اللي بالمتوسط (قطع الغيار، الدينامو) من غير سيريالات | ✅ |
| V3 | **من نفس القيود**: القيمة من الـ Valuation Layers (اللي القيود بتتعمل منها) لحد آخر اليوم بتوقيت المستخدم. فقيمة آخر الشهر = المخزن يوم 30 | ✅ |
| V4 | **قصاد الدفاتر**: **Stock Value**، و **Book Balance (134xxx)** = رصيد حسابات المخزون بتاعة الفئات في نفس التاريخ (القيود الـ Posted)، و **Difference**. أخضر لو صفر، وأصفر لو فيه فرق مع السبب المحتمل (قيد باليد على حساب المخزون، أو حركة مخزون من غير قيد). وتاب **Stock Accounts**: كل حساب، قيمته في المخزن، ورصيده، والفرق | ✅ |
| V5 | **Excel**: شيت Stock Value (الفئة، الصنف، الإجماليات، والمخزن قصاد الدفاتر، والحسابات) وشيت Serials (كل سيريال بتكلفته) | ✅ |
| V6 | **مين يشوفه**: المخازن (Storekeeper، Purchasing)، والحسابات، والإدارة. **السيلز لأ** (فيه تكاليف). أمين المخزن بيشوف الإجمالي ورصيد الدفاتر، وتاب الحسابات للحسابات بس | ✅ |

| # | الاختبار |
|---|---|
| T21 | ماتورين بـ 9,000 و 10,000 ودينامو 2 × 1,500: الماتور كمية 2، قيمة 19,000، متوسط 9,500، سيريالين بتكلفتهم. الدينامو 3,000 من غير سيريالات. والـ Difference صفر |
| T22 | التاريخ امبارح: الماتور اللي اتستلم النهارده مش موجود |
| T23 | سيريال خرج (Scrap): الكمية 1 والقيمة 9,000 وسيريال واحد |
| T24 | Excel فيه الشيتين، وأمين المخزن بيشوف التقرير، والسيلز مابيشوفش المنيو |

## 24. الـ VAT على مقدمات العملاء (v0.16، 2026-11-30) ✅
المراجعة المحاسبية على الـ pilot (2026-11-30): دفعة AQT FACTORY لـ S001 (61,426.05، الأوردر كله) اتقيّدت على 216001 من غير VAT. في قانون الـ VAT في الإمارات (المادة 25) تاريخ التوريد هو الأسبق من التسليم، **استلام الفلوس**، والفاتورة الضريبية، والفاتورة الضريبية تطلع خلال 14 يوم. المستخدم: "طبقها عادي مفيش مشكله".

| # | البند | الحالة |
|---|---|---|
| A1 | أي دفعة لأوردر بيع (على الـ PI) بتطلع لها **فاتورة ضريبية للمقدم** على طول (down payment invoice بتاعة Odoo، نفس ترقيم الفواتير 4U-INV)، بتاريخ يوم دخول الفلوس، وبنفس ضريبة سطور الأوردر (5%، أو 0% للتصدير). الوصف "Advance payment for S001 (PI001)" | ✅ |
| A2 | القيود: الدفعة من البنك إلى 133001 Customers، والفاتورة الضريبية للمقدم من 133001 إلى **216001 Advances from Customers** (الصافي) + **110002 VAT OUT** (الضريبة)، والدفعة بتدفعها (Paid). 216001 بقى فيه المقدم من غير الضريبة. مفيش analytic على سطر المقدم (مش بيع لسه) | ✅ |
| A3 | **الفاتورة الضريبية للبضاعة** (Create Tax Invoice) بتخصم كل المقدمات بالضريبة بتاعتها (سطور down payment بالسالب)، فإجماليها = الباقي، والـ VAT بتاع الأوردر بيتسجل مرة واحدة: جزء مع كل مقدم والباقي مع الفاتورة | ✅ |
| A4 | دفعة بعد الفاتورة الضريبية للبضاعة: مفيش فاتورة مقدم، بتتطبق على الفاتورة على طول. ومفيش فاتورة مقدم بأكتر من إجمالي الأوردر | ✅ |
| A5 | الدفعة رجعت Draft أو الشيك اتلغى قبل الإيداع: فاتورة المقدم بتتلغي بـ Credit Note، إلا لو الفاتورة الضريبية للبضاعة خصمتها خلاص (ساعتها بتفضل والعميل مديون بيها). شيك اترفض بعد الإيداع: الدين بيرجع على العميل وفاتورة المقدم بتفضل (المحاسب يعمل Credit Note لو المقدم اتلغى) | ✅ |
| A6 | المقدمات القديمة اللي على 216001 من غير ضريبة (قبل التحديث) وأوردرها لسه ما اتعملهوش فاتورة ضريبية: بتطلع لها فاتورة المقدم في الـ upgrade بتاريخ يوم الدفعة، بقيد تحويل من 216001 (migration 18.0.1.19.0). اللي يتعذر (عميل مسجل من غير TRN، فترة مقفولة) بيتكتب في الـ log للمحاسب | ✅ |
| A7 | مقدمات الموردين (137012) زي ما هي | ✅ |

الاختبار: `x4u_account/tests/test_x4u_advances.py` (المقدم وفاتورته، الفاتورة النهائية بتخصم، دفعة بعدها، رجوع الدفعة قبل وبعد الفاتورة، المقدم القديم)، و `x4u_sale` / `x4u_job_order` بقت تشتغل بالحالتين.

## 25. مراجعة قسم Accounting على الـ pilot (v0.17، 2026-12-01) ✅
مراجعة مدير حسابات لكل الإعدادات (المستخدم: "Yes, fix them"). كل الـ 103 قايمة في Accounting بتفتح، والحسابات الأساسية والمخزون الدائم والعملات والسنوات المالية سليمة. اتصلّح:

| # | البند | الحالة |
|---|---|---|
| R1 | الـ Fiscal Position **Non-UAE** كانت Auto من غير دولة، فبتمسك أي عميل/مورد إماراتي من غير إمارة وتحوّل الـ 5% لـ 0%. بقت لمجموعة دول **Outside the UAE** بس | ✅ |
| R2 | Fiscal Position جديدة **Designated Zone** (بتتختار على المورد، مش Auto): مشتريات 5% ← 0% (خارج النطاق) لموردين المنطقة الحرة | ✅ |
| R3 | ضريبة التصدير **0% EX** بقت في **خانة 4 (Zero rated supplies)** في إقرار الـ VAT زي 0% (قالب Odoo كان سايبها من غير خانة) | ✅ |
| R4 | journal **Vendor Bills** مالوش حساب افتراضي (كان 421001 Cost Of Sales): سطر Bill من غير منتج المحاسب بيختار حسابه | ✅ |
| R5 | ضريبة الاستيراد **5% EX**: زي قالب Odoo (رجل واحدة VAT IN في خانة 7). صح لو الضريبة بتتدفع في الجمارك؛ لو بنظام Reverse Charge في الإقرار محتاجة رجلين. 🔵 مستني رد المحاسب / المستشار الضريبي | 🟡 |

الكود: `hooks._vat_setup` (في كل `x4u_setup` وفي migration 18.0.1.20.0)، والاختبار `tests/test_x4u_vat_setup.py`.

## 26. "Tax Invoice" على الفاتورة، والمنتج المخزني من أوردر البيع بس (v0.18، 2026-12-05) ✅
من قايمة الـ Go-live (المستخدم: "Yes, start").

| # | البند | الحالة |
|---|---|---|
| T1 | **العنوان**: فاتورة العميل لشركة مسجلة في الـ VAT (عليها TRN، في الإمارات) بتطبع **Tax Invoice**، والمرتجع **Tax Credit Note** (و Draft / Cancelled قبلهم)، زي ما الـ FTA طالبة. l10n_ae كان بيحط "TAX" قبل عنوان Odoo بس لو الشركة عليها TRN، والـ pilot ماكانش عليه TRN الشركة خالص (كان في سطر الـ letterhead بس)، فكانت بتطبع "Invoice". شركة من غير TRN بتطبع عناوين Odoo زي ما هي. `scripts/set_letterhead.py` بقى يحط الـ TRN على الشركة من `private/branding/letterhead.json` (مفتاح `trn` أو الـ "TRN:" في سطر الـ contact)، فبيظهر كمان عمود VAT Amount والـ Exchange Rate بالدرهم لفاتورة بعملة تانية (l10n_ae) | ✅ |
| T2 | **المنتج المخزني** (مولد، ماتور، قطعة غيار) على فاتورة عميل لازم يكون من سطر أوردر البيع (Create Tax Invoice على الأوردر)، عشان التسليم يخرّجه من المخزن ويقيّد تكلفته. فاتورة متعملة بالإيد فيها منتج مخزني بتتحفظ Draft بس، وما بتتأكدش: الرسالة بتقول المنتج وتقول اعملها من الأوردر. الخدمات والسطور من غير منتج زي ما هي. المرتجع (Credit Note) مش ممنوع (تخفيض سعر أو مرتجع) | ✅ |

الكود: `report/account_invoice_templates.xml` (priority 99، بعد l10n_ae)، و `AccountMove._x4u_check_stock_lines` في `_post`. الاختبار `tests/test_x4u_tax_invoice.py`.

## 27. بحث واحد في كل المجالات في الـ General Ledger (v0.19، 2026-12-14) ✅
المستخدم: "عاوز يبحث في كل المجالات للكلمه الي انا ببحث بيها مش شرط مجال واحد ... دا في ال G&L فقط".

| # | البند | الحالة |
|---|---|---|
| S1 | في Accounting › Reporting › Audit Reports › **General Ledger**: الكتابة في البحث و Enter بتدوّر في **All Fields**: رقم القيد، Reference، Label، الحساب (كود واسم)، Counterpart، الـ Partner (اسم / Ref / TRN)، الـ Journal، المنتج، الضريبة، الـ Analytic (Job Order)، Matching، المبلغ، والتاريخ (dd/mm/yyyy) | ✅ |
| S2 | أكتر من كلمة: كل كلمة لازم تكون في السطر، كل واحدة في أي عمود (مثلاً "acme 5,250") | ✅ |
| S4 | **بحث أدق** (المستخدم، 2026-12-18: "at generator" كان بيجيب كل الـ generators، لأن "at" جوه كلمة gener**at**ors). بقى بياخد أول محاولة بتلاقي نتيجة: 1) الكلام كامل زي ما اتكتب، 2) كل كلمة من أول الكلمة، 3) البحث القديم (جوه الكلمات). الكلمة اللي فيها رقم بتتلاقى في أي مكان | ✅ |
| S3 | الـ General Ledger بس. باقي الـ Ledgers و Journal Items ببحث Odoo العادي. فلتر This Year لسه شغال مع البحث | ✅ |

الكود: `AccountMoveLine.x4u_search_all` و view `view_account_move_line_filter_x4u_ledger`. الاختبار `test_x4u_ledger.test_search_all_fields`.

## 28. Excel تقرير Stock Value للمحاسب (v0.19، 2026-12-14) ✅
التقرير كان بيفتح للمحاسب على الشاشة، و **Export Excel** بيقع برسالة صلاحيات على الـ Lots (صفحة Serials). بقى بيقرا اسم السيريال بس من غير صلاحية زيادة للدور. الاختبار `test_x4u_stock_value.test_accountant_exports_the_serials`.

## 29. تحميل كل التقارير PDF أو Excel (v0.20، 2026-12-18) ✅
المستخدم: "افتح موضوع التحميل دا لكل الريبورتات بردو بحيث اقدر احمله كملف علي الجهاز سواء PDF OR EXCEL".

السبب: التقارير اللي بتفتح كقائمة (General Ledger، الـ Ledgers، الـ Due Lists ...) مالهاش PDF في Odoo، والـ Export بتاعه مقفول على المحاسب. ما فتحناش حق "Access to export feature" لأنه بيفتح تصدير كل قوايم السيستم.

| # | البند | الحالة |
|---|---|---|
| D1 | زرار **Download** فوق القايمة: PDF أو Excel بنفس اللي على الشاشة (الفلتر والبحث، الـ Group By، الأعمدة الظاهرة، الترتيب). لو في سطور متعلّم عليها بينزّلها هي بس | ✅ |
| D2 | قايمة متجمعة: كمان **PDF - Totals only** و **Excel - Totals only** (سطر لكل حساب / Partner) | ✅ |
| D3 | فين: الـ Ledgers، Journal Items، الفواتير والـ Bills، المدفوعات، Due Lists، Customer / Vendor Balances، Bank Statements، الشيكات، Tax Details، Analytic، الأصول، Invoice Analysis (view القايمة)، MIS Budgets، Audit Trail، Order Profitability، Stock Value، وقوايم المخزن (Quants، Moves). مش في Contacts | ✅ |
| D4 | الصلاحيات: أدوار المحاسبة لتقارير المحاسبة، والمخزن لتقارير المخزن. السيرفر بيراجع الموديل والدور، والبيانات بصلاحيات المستخدم نفسه | ✅ |
| D5 | الـ PDF: A4 بالعرض، العنوان والفلتر ورأس الجدول في كل صفحة، رقم الصفحة وعدد السطور تحت، والإجمالي في الآخر. القايمة الطويلة بتتطبع على أجزاء وتتجمع في ملف واحد (9,090 سطر = 480 صفحة في 54 ثانية). الحد 20,000 سطر، وبعده Excel أو Totals only | ✅ |
| D6 | الـ Excel: أرقام وتواريخ حقيقية، المجموعات بتتفتح وتتقفل، والنص اللي بيبدأ بـ "=" بيفضل نص | ✅ |
| D7 | **Stock Value**: زرار Export PDF جنب Export Excel | ✅ |
| D8 | (v0.21، 2026-12-19) مربع اختيار جنب اسم كل مجموعة (حساب، عميل، مورد...): بيحدد كل سطورها، حتى المقفولة واللي مش ظاهرة على الشاشة. ينفع أكتر من مجموعة، وتشيل منها سطر. الزرار بيكتب العدد: **Download (96)**، والإجمالي تحت بيبقى للمتعلّم بس، والملف مكتوب فيه "Selected: ...". المربع اللي في رأس الجدول بيحدد كل نتيجة البحث، ومرة تانية بيلغي. تغيير البحث أو الترتيب بيلغي التعليم | ✅ |

ملف الـ General Ledger فيه حركة الفترة بس. الرصيد الافتتاحي والرصيد الجاري في **General Ledger (Print)**.

الكود: `models/x4u_list_download.py`، `controllers/x4u_list_download.py`، `report/list_download_templates.xml`، `static/src/list_download/`. الاختبار `tests/test_x4u_list_download.py`.

## 30. أزرار وتواريخ فوق الـ Ledgers، وأسماء تانية للعميل والمورد (v0.22، 2026-12-19)
فريق الحسابات: "عاوزين يحددوا تاريخ من فترة كذا لكذا ... مش عاوزين كل القيود". والمستخدم: فلتر الـ Partner بالاسم اللي في Focus مابيجيبش حاجة.

| # | البند | الحالة |
|---|---|---|
| B1 | فوق الـ **General Ledger**: أزرار **All / Customers / Suppliers / Bank & Cash / Stock**، تختار قبل البحث. Customers و Suppliers هما حسابات الـ Customer / Vendor Ledger (مع المقدمات)، فجنب البنك أو المخزون من القيد مش بيظهر. Bank & Cash = حسابات البنك والكاش، Stock = 134xxx | ✅ |
| B2 | Customers و Suppliers بيفتحوا سطر لكل Partner، لو المستخدم مش عامل Group By بنفسه | ✅ |
| B3 | البحث في All Fields بيدوّر جوه الجزء المختار (المحاولات بتاعة §27 S4 كمان) | ✅ |
| B4 | **From / To** فوق الـ General و Customer و Vendor و Partner Ledger: القايمة والإجماليات و Download بيتغيروا على طول. بيشيل This Year، و Clear dates بيرجّعه. الإجمالي ساعتها حركة الفترة، مش الرصيد | ✅ |
| B5 | **Other Names** على العميل والمورد (مفصولة بفاصلة): أي اسم منهم بيجيبه في كل بحث عن Partner وفي All Fields. المستندات بتفضل بالاسم الأصلي | ✅ |

الكود: `account.move.line.x4u_ledger_part`، `res.partner.x4u_other_names`، `static/src/ledger_bar/`. الاختبار `tests/test_x4u_ledger_bar.py`.

## 31. كشف حساب العميل والمورد، وقايمة الأصناف (v0.23، 2026-12-19)
فريق الحسابات: "الطباعه للمطابقه مع العميل"، على شكل كشف مورد عندهم (فواتير مفتوحة، شيكات مؤجلة، دفعات مش مربوطة، أعمار). كشف OCA (Partner Outstanding Statement) مافيهوش الشيكات ولا جدول للدفعات، وفاضل زي ما هو.

| # | البند | الحالة |
|---|---|---|
| E1 | **Statement of Account**، PDF على ورق الشركة و Excel (صفحة لكل عميل). من Receivables & Payables › Customer Statement / Supplier Statement، ومن Action على العميل (أو على كذا عميل)، ومن زرار فوق الـ Ledgers (للي على الشاشة أو المتعلّم، وبنفس التواريخ). من غير أسماء = كل اللي عليه رصيد | ✅ |
| E2 | **Open Invoices** في يوم معيّن: الرقم، الـ LPO / Reference، تاريخ الفاتورة والاستحقاق، الأيام (من تاريخ الفاتورة)، أيام التأخير (من الاستحقاق)، القيمة، المدفوع، الباقي. زي ما كان في آخر اليوم ده: فاتورة اتدفعت بعده لسه مفتوحة فيه | ✅ |
| E3 | الدفعات والـ Credit Notes اللي مش مربوطة بفاتورة في **جدول لوحدها** (المستخدم، 2026-12-19)، مش متخصمة من فاتورة معيّنة | ✅ |
| E4 | فوق: **Total Overdue** (اللي عدى استحقاقه، بعد خصم الدفعات اللي مش مربوطة)، **Pending Cheques** (مخصومة من الرصيد أصلاً)، **Total Outstanding**. وتحت: الأعمار 0-30 / 31-60 / 61-90 / +90 من تاريخ الفاتورة (زي §5)، ومكان التوقيع | ✅ |
| E5 | **All Movements** من تاريخ لتاريخ: رصيد افتتاحي، كل حركة، الرصيد بعدها، ورصيد نهائي | ✅ |
| E6 | حساب العميل بس (Receivable / Payable، والمقدم اللي اتقيّد بقيد على 216001 / 137012): مفيش بنك ولا مخزون. كل عملة كشف لوحدها، إلا All Movements لعميل بأكتر من عملة: رصيد واحد بعملة الدفاتر | ✅ |
| E7 | **Customers › Items Sold** و **Vendors › Items Bought**: كل سطور الفواتير المؤكدة، بحث بالصنف والشركة ورقم الفاتورة، و From / To و Download. القيمة قبل الـ VAT بعملة الشركة، والـ Credit Notes في عمود لوحدها. المقدمات مش أصناف | ✅ |
| E8 | الضغط في أي مكان على سطر في الـ Ledgers بيفتح الفاتورة أو الدفعة أو القيد | ✅ |

الكود: `wizard/x4u_statement.py` (الأرقام)، `report/x4u_statement.py` (الجداول، واحدة للـ PDF والـ Excel)، `views/invoice_item_views.xml`، `static/src/ledger_bar/`. الاختبار `tests/test_x4u_statement.py`.

## 32. إذن التسليم الأول وبعده الـ Tax Invoice، من غير أمر بيع (v0.24، 2026-12-25)
المستخدم: "خرجت من ال delivery note ... دا توثر علي الكميه في المخزن، بالنسبه للحسابات توثر عليها بال TAX INVOICE". قاعدة §26 T2 كانت بترفض الفاتورة حتى لو البضاعة خرجت فعلاً.

| # | البند | الحالة |
|---|---|---|
| D1 | إذن التسليم بينزّل الكمية وبيقيّد التكلفة (Cost of Sales / Inventory). الـ Tax Invoice بتقيّد الإيراد والـ VAT وحساب العميل بس، والتكلفة مابتتكررش | ✅ |
| D2 | فاتورة متعملة بالإيد فيها منتج مخزني بتتأكد لو نفس العميل (أو عنوان تابع له) استلم الكمية دي بإذن تسليم مؤكد من غير أمر بيع، ولسه ماتفوترتش | ✅ |
| D3 | الكمية بتتحسب: اللي خرج - اللي رجع - اللي اتفوتر + الـ Credit Notes. فنفس التسليم مايتفوترش مرتين | ✅ |
| D4 | لو مفيش تسليم يغطي الكمية، الفاتورة تفضل Draft والرسالة تقول أكّد إذن التسليم الأول، أو اعملها من الأوردر. تسليم أمر البيع بيتفوتر من الأوردر بس | ✅ |

الكود: `AccountMove._x4u_delivered_not_invoiced` و `_x4u_check_stock_lines`. مفيش خانات جديدة في الداتا بيز. الاختبار `tests/test_x4u_tax_invoice.py`.

## 33. فاتورة المقدم اللي رجعت Draft بترجع تاخد دفعتها (v0.25، 2026-12-28)
مراجعة تجربة المستخدم على 4U / 2026: الـ Advance Tax Invoice اتعملها Reset to Draft و Cancel واتأكدت تاني، ففضلت **Not Paid** ودفعتها جنبها مش مربوطة. المستخدم: "أيوه، صلّحهم".

| # | البند | الحالة |
|---|---|---|
| R1 | لما فاتورة المقدم تتأكد تاني بتاخد دفعتها لوحدها، قبل فاتورة البضاعة أو بعدها. نفس الفاتورة ونفس الرقم | ✅ |
| R2 | لو الدفعة نفسها اترجعت Draft، الفاتورة تفضل Not Paid | ✅ |
| R3 | الفواتير اللي حصل فيها كده قبل التحديث بتتربط وقت التحديث (migration 18.0.1.29.0) | ✅ |

الكود: `AccountMove._x4u_relink_advance_payments` في `models/account_advance.py`. الاختبار `tests/test_x4u_advances.py`.

## 34. الـ Aged Partner Balance مابقاش يطلع فاضي من غير سبب (v0.26، 2026-12-29)
المستخدم: "مش بيطلع نتيجه". التلات محاولات كانت: حساب Customers مع مورد، وحساب Outstanding Receipts مرتين (مرة منهم والتاريخين معكوسين). الحسابات دي مفيهاش مبالغ مفتوحة للشريك ده.

| # | البند | الحالة |
|---|---|---|
| G1 | الشاشة بتفتح على كل العملاء والموردين: **Customers** و **Suppliers** متعلّمين والحسابات متحطوطة | ✅ |
| G2 | الحسابات اللي بتتختار: عملاء وموردين بس | ✅ |
| G3 | الخانة اسمها **Only Entries From** ومكتوب إنها تتساب فاضية. لو بعد تاريخ التقرير، السيستم بيقول | ✅ |
| G4 | لو مفيش نتيجة، رسالة بالسبب: الفواتير مدفوعة، أو المبلغ المفتوح في حساب تاني باسمه | ✅ |
| G5 | لو اتختار Contact تابع لشركة، التقرير بيجيب الشركة | ✅ |

الكود: `models/account_age_config.py`.

## 35. المدين فوق والدائن تحت في القيد (v0.26، 2026-12-29)
طلب المحاسبين. في تاب Journal Items بتاع أي قيد أو فاتورة، وفي الـ Day Book و Journals Audit (شاشة و PDF و Excel): سطور الـ Debit الأول، وبعدها الـ Credit. ترتيب عرض بس، القيود نفسها ما اتغيرتش. الكود: `views/aged_partner_balance_views.xml` و `report/journal_ledger.py`.

**v0.27، 2026-12-30:** نفس الترتيب في قائمة **Journal Items** (وسطور القيود اللي بتتفتح من كارت الـ Journal)، قيد قيد. ليها View لوحدها، والـ Ledgers فضلت بترتيبها عشان الرصيد التراكمي. الكود: `views/account_move_line_views.xml`.

## 36. الـ Profit and Loss لأي فترة (v0.28، 2026-12-30)
المستخدم: "مقدرش احدد فتره معينه او شهر معين اشوف الربح والخساره". التقرير كانت أعمدته ثابتة على تاريخ النهارده (This Month / Last Month / Year to Date / Last Year).

| # | البند | الحالة |
|---|---|---|
| D1 | خانتين **From** و **To** فوق الـ Profit and Loss، اليوم الأول (dd/mm/yyyy)، وزرار Clear dates يرجّع الأعمدة العادية | ✅ |
| D2 | لما تتكتب التواريخ: عمود واحد **Chosen Period** بالفترة | ✅ |
| D3 | تاريخ واحد = شهر: From لوحدها بتكمّل لآخر شهرها، و To لوحدها بتبدأ من أول شهرها | ✅ |
| D4 | Print و Export والقيود اللي ورا الرقم على نفس الفترة، والتواريخ بتفضل بعد الرجوع من القيود | ✅ |
| D5 | مفيش حاجة بتتحفظ على التقرير: كل مستخدم له فترته. باقي التقارير زي ما هي | ✅ |

الكود: `models/mis_report_instance.py` و `static/src/period_bar/` (التواريخ في الـ context، من غير تعديل في OCA).

## 37. حسابات المبيعات المنفصلة في الـ Profit and Loss (v0.29، 2026-12-31)
Focus بيفصل في 2026 كام حساب مبيعات وتكلفة لوحدهم. الحسابات دي موجودة على قاعدة 2026 بس (`410015` إلى `410018`، و `421007` إلى `421009`)، والتقرير لازم يشيلها في سطوره.

| # | البند | الحالة |
|---|---|---|
| S1 | `410015` و `410016` و `410017` في سطر Generator Sales، و `410018` في سطر Other Operating Revenue | ✅ |
| S2 | حسابات التكلفة داخلة لوحدها من نوع الحساب، وسطر Accounts Not in This Report فاضل 0 | ✅ |
| S3 | الشركات التانية (4U / 2027 و ATA) ما بيتضافش عندها حسابات، وتقريرها زي ما هو | ✅ |

الكود: `data/mis_report_data.xml`.
