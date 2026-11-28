---
doc_id: GUIDE-HCC-001
title: HCC Reference Guide Excerpt (Synthetic)
doc_type: hcc_reference
patient_id:
date_of_service: 2026-01-01
provider_type:
synthetic: true
---
SYNTHETIC DOCUMENT. A simplified, illustrative summary written for testing. Category numbers follow the published CMS-HCC V28 model as understood at the time of writing, but this is not an official reference and must be checked against current CMS mappings before any real use.

## Overview
Hierarchical Condition Categories (HCCs) group ICD-10-CM diagnosis codes into categories that predict healthcare cost. Each patient's documented HCCs, together with demographic factors, produce a risk adjustment factor (RAF) score. The CMS-HCC version 28 model (V28) is used for Medicare Advantage payment in 2026. Many ICD-10-CM codes do not map to any payment HCC.

## Hierarchies
Within a related group of conditions, only the most severe HCC counts toward the RAF score. For example, if a patient has codes that map to both Diabetes with Chronic Complications and Diabetes with Glycemic, Unspecified, or No Complications, only the more severe category is counted. Coders should still report every supported code; the hierarchy is applied when the RAF score is calculated.

## Diabetes
Under V28, HCC 37 is Diabetes with Chronic Complications and HCC 38 is Diabetes with Glycemic, Unspecified, or No Complications. Type 2 diabetes with diabetic polyneuropathy (E11.42) and type 2 diabetes with diabetic chronic kidney disease (E11.22) map to HCC 37. Type 2 diabetes without complications (E11.9) maps to HCC 38. In V28, the diabetes HCCs carry the same coefficient, so specificity matters mostly for accuracy and audit defensibility.

## Heart Failure
HCC 226 is Heart Failure, Except End-Stage and Acute. Chronic systolic (congestive) heart failure (I50.22) and unspecified heart failure (I50.9) map to HCC 226. Documentation should state the type and acuity of heart failure, for example chronic systolic heart failure with reduced ejection fraction.

## Chronic Kidney Disease
CKD stage 3a (N18.31) maps to HCC 329, Chronic Kidney Disease, Moderate (Stage 3, Except 3B). CKD stage 3b (N18.32) maps to HCC 328. CKD stage 4 (N18.4) maps to HCC 327. CKD stage 3 unspecified (N18.30) maps to HCC 329. The stage must be stated in the note; an eGFR value alone does not establish the stage for coding.

## Mental Health
Major depressive disorder, recurrent, moderate (F33.1) maps to HCC 155, Major Depression, Moderate or Severe, without Psychosis. Under V28, major depressive disorder documented as single episode unspecified (F32.9) or mild does not map to a payment HCC, so severity documentation is important.

## Lung Disease
Chronic obstructive pulmonary disease (J44.9) maps to HCC 280. A suspected or possible COPD diagnosis in an outpatient note is not coded; the symptoms such as cough (R05.9) are coded instead until the diagnosis is confirmed, for example by spirometry.

## Cancer
Active breast cancer (for example C50.911) maps to HCC 23. A personal history of breast cancer with no current treatment and no evidence of disease is coded Z85.3, which does not map to a payment HCC.

## Conditions Without a Payment HCC
Essential hypertension (I10), hyperlipidemia (E78.5), old myocardial infarction (I25.2), long-term insulin use (Z79.4) and cough (R05.9) do not map to a payment HCC in V28. They should still be coded when documented, because they describe the patient's condition.
