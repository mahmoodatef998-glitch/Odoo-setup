# UAT — دورة كاملة على الـ pilot (بعد المراحل 1-4)

الهدف: فريق الحسابات والتشغيل يمشوا دورة كاملة على الـ pilot الفاضي، **ويقروا التقارير بعد كل حركة**: شراء مواد بسيريال ← استلام بالـ Delivery Note ← Bill من الاستلام ← دفع للمورد ← عرض سعر و PI ودفعة العميل ← Job Order وتجميع المولد ← فاتورة ضريبية وتسليم.

الـ pilot اتفضّى من كل الحركات يوم 2026-11-30 (`scripts/reset_movements.py`)، فكل الأرقام بتبدأ من 1 وكل الأرصدة صفر. المراحل بالتفصيل: [Phase 1](phase1-inventory-accounting.md)، [Phase 2](phase2-receipts-bills.md)، [Phase 3](phase3-numbering-vat.md)، [Phase 4](phase4-ledgers-roles.md).

## قبل ما تبدأ
- كل خطوة بالمستخدم بتاع الـ role بتاعها: **Salesperson**، **Accountant**، **Operation Manager**، **Purchasing & Storekeeper** (واحد بيشتري وبيستلم).
- الأسعار في المثال **أرقام تجربة**، مش أسعار حقيقية. اكتبها زي ما هي علشان القيود تطلع زي الجداول تحت.
- المولد: **Cummins Diesel Generator Set 100 kVA** (`4U-C100`)، الدينامو **4U**. الـ BoM بتاعه من الكتالوج:
  - ماتور `ENG-6BT5.9-G1` (Engines، سيريال إجباري)
  - دينامو `ALT-4U-100` (Alternators، السيريال في نفس عمود Serials)
  - Canopy `CAN-C100` (Genset Bodies، سيريال إجباري)
- الـ Overhead العام **20%** (Settings ← Manufacturing ← Generator overhead).
- بعد كل خطوة فيه ✅ بالتقرير اللي تفتحوه والرقم اللي لازم يطلع. القيود كلها في Accounting ← Accounting ← **Journal Items** (فلتر بالمرجع)، وفيها عمود **Counterpart**.

## الخطوة 0: الكروت (Accountant)
- Contacts ← New: **مورد تجربة** (شركة)، البلد United Arab Emirates، TRN **`100123456700003`**.
  - ✅ جرّب الأول TRN غلط (`12345`) ← بيرفض: *must be 15 digits*. وبعد الـ TRN الصح ✅ **VAT Registered (UAE)** اتعلّمت لوحدها.
- Contacts ← New: **عميل تجربة** (شركة)، الإمارات، TRN **`100987654300003`**.
- ✅ **AQT TRADING**: الـ TRN بتاعه 7 أرقام، صلّحه لـ 15 رقم (لو مش معاك الرقم الحقيقي سيبه، بس ما تعملوش عليه فواتير).

## الخطوة 1: أمر الشراء (Purchasing)
Purchase ← Orders ← New، المورد: **مورد تجربة**:

| الصنف | الكمية | السعر |
|---|---|---|
| ENG-6BT5.9-G1 | 1 | 22,000 |
| ENG-6BT5.9-G1 | 1 | 23,000 |
| ALT-4U-100 | 1 | 7,200 |
| ALT-4U-100 | 1 | 7,600 |
| CAN-C100 | 1 | 8,800 |
| **الإجمالي** | | **68,600** + VAT 5% = **72,030** |

- Confirm (والـ Operation Manager يعمل Approve لو طلب).
- ✅ الرقم **PO001**. ✅ زرار **Print PO** ظاهر فوق ← الـ PDF بشروط الدفع.
- ✅ مفيش قيد (أمر الشراء لوحده مالوش قيد).
- ✅ مفيش زرار **Create Bill** على الـ PO قبل الاستلام (x4u_purchase 1.6): فاتورة المورد بتتعمل من الاستلام، والدفع المقدم بـ **Record Vendor PI**.

## الخطوة 2: الاستلام (Purchasing & Storekeeper)
Receive Products من الـ PO (أو Inventory ← Receipts ← **WH/IN/00001**):
- سيريال كل ماتور (مثلًا `ENG-T-0001` للي بـ 22,000 و `ENG-T-0002` للي بـ 23,000) وسيريال الـ Canopy (`CAN-T-0001`) وسيريالات الدينامو (`ALT-T-0001, ALT-T-0002`) كلهم في نفس عمود **Serials**.
- **Vendor Invoice No.**: `TEST-INV-001`.
- Validate من غير Delivery Note ← ✅ بيرفض: *Attach the vendor's Delivery Note*. ركّب صورة أو PDF في خانة **Delivery Note** ← Validate.

| القيد | مدين | دائن |
|---|---|---|
| WH/IN/00001 | 134004 Stock - Raw Material **68,600** | 212006 Goods Received Not Invoiced **68,600** |

- ✅ الـ Accountant: إشعار في الـ **Inbox** (Discuss) فيه رقم الاستلام، و `TEST-INV-001`، والأصناف بالسيريالات، والـ Delivery Note مرفق؛ ومهمة **Vendor bill: WH/IN/00001**.
- ✅ Inventory ← Reporting ← **Stock Valuation** = **68,600**. والدينامو في كارت المنتج Cost = **7,400** (المتوسط)، والماتور كل سيريال بسعره (Lots/Serial Numbers: 22,000 و 23,000).
- ✅ Audit Reports ← **General Ledger** ← حساب 134004: **68,600.00 Dr**، والـ Counterpart `212006 Goods Received Not Invoiced`.

## الخطوة 3: فاتورة المورد من الاستلام (Accountant)
الـ Bill اتعمل **مسودة لوحده** مع الـ Validate (2026-11-26): افتحه من الإشعار في الـ Inbox أو من المهمة **Vendor bill: WH/IN/00001** (أو Accounting ← Vendors ← Bills).
- ✅ السطور فيه بالكميات اللي وصلت، والـ Bill Reference = `TEST-INV-001`، والـ Delivery Note في الـ chatter.
- راجع الـ Bill Date ← **Confirm** ← ✅ الرقم **`4U-BILL-2026-0001`**، والمهمة اتقفلت.

| القيد | مدين | دائن |
|---|---|---|
| 4U-BILL-2026-0001 | 212006 GRNI **68,600** + 110003 VAT IN **3,430** | 211001 Suppliers **72,030** |

- ✅ 212006 رصيده **صفر** (الاستلام والـ Bill قفلوا بعض).
- ✅ Partner Reports ← **Vendor Ledger**: مورد تجربة **72,030.00 Cr**.
- ✅ Audit Reports ← Tax Report: ضريبة المشتريات **3,430**.

## الخطوة 4: الدفع للمورد (Accountant)
على الـ Bill ← **Pay** ← Journal: Bank ← Create Payment.

| القيد | مدين | دائن |
|---|---|---|
| PBNK1/2026/00001 | 211001 Suppliers **72,030** | 131204 Bank **72,030** |

- ✅ الـ Bill بقى **Paid**، و Vendor Ledger: مورد تجربة **0.00**.
- ✅ الدفعة على البنك على طول (مفيش Outstanding Payments، x4u_account 1.16).

## الخطوة 5: عرض السعر والـ PI (Salesperson)
Sales ← New: **عميل تجربة**، المولد Cummins 100 kVA (دينامو 4U)، ✅ Supply: **Assembly** لوحده.
- السعر من الكتالوج بيتحط لوحده؛ **للتجربة غيّره لـ 60,000** (+ VAT 5% = **63,000**).
- اطبع العرض ← ✅ بشكل QT 1112 (الـ letterhead، والـ datasheet، والـ Terms).
- العميل وافق ← **Confirm Quotation** ← ✅ الشريط فوق بقى **Accepted**، والسعر والكمية اتقفلوا (جرّب تغيّر السعر ← ✅ يقول Back to Quotation). ومفيش Job Order ولا قيد.
- **Create PI** ← ✅ PDF مكتوب عليه "not a tax invoice" ← يتبعت للعميل. (لو العميل بعت الـ LPO الأول، Send to Accountant بيعمل الـ PI لوحده.)
- ✅ تحت الـ LPO فيه **Checklist**: علامة خضرا قدام كل حاجة جت، وحمرا قدام اللي ناقص.
- LPO Number و LPO Date و LPO File، وإيصال التحويل في Payment Receipts ← **Send to Accountant** ← ✅ الشريط **With Accountant**.
- ✅ الرقم **S001**، ومفيش قيد لسه.

## الخطوة 6: دفعة العميل والتأكيد (Accountant)
أوردر البيع ← **Check & Confirm**: شاشة واحدة فيها ملف الـ LPO وإيصال التحويل والمبلغ 63,000 على Bank ← **Confirm** ← الـ PO اتعلّم Matches، والدفعة اتسجلت، والأوردر اتأكد، والـ Job Order اتعمل (**MO001**). (لو الـ PO مش مطابق: **PO Doesn't Match**.)

| القيد | مدين | دائن |
|---|---|---|
| دفعة العميل | 131204 Bank **63,000** | 133001 Customers **63,000** |
| فاتورة المقدم **4U-INV-2026-0001** (Advance payment for S001 (PI001)) | 133001 Customers **63,000** | 216001 Advances from Customers **60,000** + 110002 VAT OUT **3,000** |

- ✅ فاتورة ضريبية للمقدم طلعت لوحدها بتاريخ الدفعة (الـ VAT مستحقة لما الفلوس تدخل، x4u_account 1.19)، وهي **Paid**.
- ✅ Customer Ledger: عميل تجربة **0.00**، و 216001: **60,000 Cr** (المقدم من غير الضريبة).
- ✅ Audit Reports ← Tax Report: ضريبة المبيعات **3,000** في شهر الدفعة.

## الخطوة 7: صرف الخامات (Operation Manager / Storekeeper)
Job Order MO001 ← **Deliver Materials**: ✅ السيريالات متختارة لوحدها، الأقدم في المخزن (الماتور `ENG-T-0001`). **للتجربة غيّر الماتور لـ `ENG-T-0002`** (اللي بـ 23,000) علشان القيود تطلع زي الجدول ← Confirm.
- لو قطعة ناقصة من المخزن: **Buy Missing Parts** على الـ Job Order (Purchasing) بيعمل RFQ لكل مورد بضغطة.
- **تغيير قطعة** (Operation Manager، قبل Deliver Materials، x4u_job_order 1.30): تاب **Components** ← امسح سطر الكانوبي ← Add a line ← اكتب "Canopy": ✅ اللي ليه رصيد في المخزن بيطلع الأول ← Save ← ✅ الـ chatter: "Part removed" و "Part added"، ومفيش رفض "linked to another operation". **رجّع الكانوبي الأصلي بنفس الطريقة** قبل الصرف علشان القيود تطلع زي الجدول.

## الخطوة 8: المولد خلص (Operation Manager)
Job Order ← **Finish** ← بيفتح شاشة المولد على طول ← Finish Job Order ← ✅ سيريال المولد = سيريال الماتور `ENG-T-0002`.

| القيد | مدين | دائن |
|---|---|---|
| صرف الخامات (MO001) | 134002 Work In Progress **39,200** (23,000 + 7,400 + 8,800) | 134004 Stock - Raw Material **39,200** |
| المولد خلص (MO001) | 134001 Stock - Finished Goods **47,040** | 134002 WIP **39,200** + 530082 Overhead Applied **7,840** (20%) |

- ✅ 134002 WIP رصيده **صفر**.
- ✅ 134004 فاضل فيه **29,400** (ماتور `ENG-T-0001` بـ 22,000 + دينامو بـ 7,400)، و Stock Valuation = 29,400 خامات + 47,040 مولد.
- ✅ مفيش ولا سطر على 421001 Cost Of Sales لسه.

## الخطوة 9: الفاتورة الضريبية والتسليم (Accountant)
أوردر البيع ← **Create Tax Invoice** ← OK (بضغطة واحدة بتتعمل وتتأكد) ← ✅ الرقم **`4U-INV-2026-0002`**، فيها المولد 63,000 وتحته خصم المقدم -63,000، والإجمالي **0.00**، وتحت اسم العميل **TRN: 100987654300003**، والـ Confirm سلّم المولد (**WH/OUT/00001**).

| القيد | مدين | دائن |
|---|---|---|
| 4U-INV-2026-0002 | 216001 Advances **60,000** + 110002 VAT OUT **3,000** (خصم المقدم) | 410002 Sales Generators **60,000** + 110002 VAT OUT **3,000** |
| WH/OUT/00001 | 421001 Cost Of Sales **47,040** (عليه Analytic الـ Job Order) | 134001 Stock - Finished Goods **47,040** |

- ✅ الفاتورة المطلوب عليها **0.00** (المقدم اتخصم فيها)، و 216001 **صفر**، و Customer Ledger: عميل تجربة **0.00**، والـ VAT بتاع الأوردر 3,000 اتسجل مرة واحدة (مع المقدم).
- ✅ الفاتورة فيها الإيراد والضريبة بس، مفيش سطور تكلفة.
- ✅ على الفاتورة زرار **Delivery Notes** ← WH/OUT/00001، وعلى إذن التسليم **Tax Invoice: 4U-INV-2026-0002** وجدول **Generator Serial Numbers**.
- ✅ اطبع الفاتورة ← العنوان **Tax Invoice 4U-INV-2026-0002** (مش "Invoice")، وفاتورة المقدم 0001 كمان **Tax Invoice** (x4u_account 1.21).
- ✅ جرّب الغلط: Accounting ← Customers ← Invoices ← New، العميل نفسه وسطر فيه المولد ← **Confirm** ← بيرفض: *... is a stock product, so it is invoiced from its sales order*. امسح المسودة.

## الأرصدة بعد كل خطوة
Audit Reports ← **Trial Balance** (أو General Ledger) بعد كل خطوة. Dr = مدين، Cr = دائن، والفاضي = صفر.

| الحساب | 2 استلام | 3 Bill | 4 دفع مورد | 6 دفعة عميل | 8 Finish | 9 فاتورة وتسليم |
|---|---|---|---|---|---|---|
| 134004 Raw Material | 68,600 Dr | 68,600 Dr | 68,600 Dr | 68,600 Dr | 29,400 Dr | 29,400 Dr |
| 134002 WIP | | | | | | |
| 134001 Finished Goods | | | | | 47,040 Dr | |
| 212006 GRNI | 68,600 Cr | | | | | |
| 110003 VAT IN | | 3,430 Dr | 3,430 Dr | 3,430 Dr | 3,430 Dr | 3,430 Dr |
| 211001 Suppliers | | 72,030 Cr | | | | |
| 131204 Bank | | | 72,030 Cr | 9,030 Cr | 9,030 Cr | 9,030 Cr |
| 133001 Customers | | | | | | |
| 216001 Advances from Customers | | | | 60,000 Cr | 60,000 Cr | |
| 530082 Overhead Applied | | | | | 7,840 Cr | 7,840 Cr |
| 421001 Cost Of Sales | | | | | | 47,040 Dr |
| 410002 Sales Generators | | | | | | 60,000 Cr |
| 110002 VAT OUT | | | | 3,000 Cr | 3,000 Cr | 3,000 Cr |

## قيمة المخزن
Inventory ← Reporting ← **Stock Value** ← التاريخ النهارده ← View:
- ✅ **Stock Value 29,400** = **Book Balance** 29,400، والـ Difference صفر (أخضر: The stock and the books agree).
- ✅ Products by Category: تحت Engines الماتور بـ 22,000، وتحت Alternators الدينامو بـ 7,400. اضغط على الماتور ← سيريال `ENG-T-0001` بـ 22,000.
- غيّر التاريخ لليوم اللي قبل الاستلام ← ✅ صفر. **Export Excel** ← ✅ شيت Stock Value وشيت Serials.

## في الآخر
- ✅ **Trial Balance**: إجمالي المدين = إجمالي الدائن.
- ✅ **Profit and Loss** (Generic Statements): إيراد 60,000 − تكلفة 47,040 + Overhead Applied 7,840 = **20,800** ربح. (الـ Overhead Applied بيقفل قصاد مصاريف المصنع الحقيقية لما تتسجل.)
- ✅ **Balance Sheet**: خامات 29,400 + VAT IN 3,430 − البنك 9,030 (اتدفع للمورد 72,030 ودخل من العميل 63,000) = **23,800** = VAT OUT 3,000 + ربح السنة 20,800.
- ✅ **Job Order ← Profitability**: 60,000 − 47,040 = **12,960** (المولد بتكلفة سيريالاته + 20%).
- ✅ **Tax Report**: مبيعات 3,000 VAT OUT، ومشتريات 3,430 VAT IN، كل واحدة في سطر.
- ✅ في أي تقرير (General Ledger، Partner Ledger، Bank Book) اضغط على السطر ← بيفتح القيد نفسه.
- ✅ البحث بالسيريال `ENG-T-0002` في Receipts و Deliveries و Manufacturing Orders و Generator Cards بيلاقيه.

لو أي رقم طلع مختلف، ابعتولي صورة الـ Journal Entry والتقرير.
