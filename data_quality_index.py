"""
ClinicalFlow AI - Data Quality Index (DQI) Calculator
======================================================
A weighted scoring system to assess clinical trial data quality
at patient, site, and study levels.

DQI Formula:
DQI = 100 - Σ(Wi × Di)

Where:
- Wi = Weight for metric i
- Di = Deficiency rate for metric i (% of issues)

Weights are assigned based on regulatory impact and patient safety priority.
"""

import pandas as pd
import numpy as np
from dataclasses import dataclass
from typing import Dict, List, Optional
import os

@dataclass
class DQIWeights:
    """Configurable weights for DQI calculation - prioritizes patient safety"""
    missing_visits: float = 0.15          # High impact - affects safety monitoring
    missing_pages: float = 0.12           # Affects data completeness
    open_queries: float = 0.15            # Data quality concerns
    non_conformant_data: float = 0.10     # Protocol compliance
    uncoded_terms: float = 0.08           # Regulatory reporting
    lab_issues: float = 0.12              # Safety data integrity
    sae_discrepancies: float = 0.18       # CRITICAL - Patient safety
    unsigned_crfs: float = 0.05           # Regulatory compliance
    unverified_sdv: float = 0.05          # Source data verification

class DataQualityIndex:
    """
    Calculates Data Quality Index at multiple levels:
    - Patient level: Individual subject data quality
    - Site level: Aggregated site performance
    - Study level: Overall trial data quality
    """

    def __init__(self, weights: Optional[DQIWeights] = None):
        self.weights = weights or DQIWeights()

    def calculate_patient_dqi(self, patient_data: Dict) -> Dict:
        """Calculate DQI for a single patient"""
        deductions = 0
        details = {}

        # Missing visits penalty
        missing_visits = patient_data.get('missing_visits', 0)
        expected_visits = patient_data.get('expected_visits', 1)
        if expected_visits > 0:
            mv_rate = min(missing_visits / expected_visits, 1.0)
            deduction = self.weights.missing_visits * mv_rate * 100
            deductions += deduction
            details['missing_visits'] = {'rate': mv_rate, 'deduction': deduction}

        # Missing pages penalty
        missing_pages = patient_data.get('missing_pages', 0)
        total_pages = patient_data.get('total_pages', 1)
        if total_pages > 0:
            mp_rate = min(missing_pages / total_pages, 1.0)
            deduction = self.weights.missing_pages * mp_rate * 100
            deductions += deduction
            details['missing_pages'] = {'rate': mp_rate, 'deduction': deduction}

        # Open queries penalty
        open_queries = patient_data.get('open_queries', 0)
        total_crfs = patient_data.get('total_crfs', 1)
        if total_crfs > 0:
            oq_rate = min(open_queries / total_crfs, 1.0)
            deduction = self.weights.open_queries * oq_rate * 100
            deductions += deduction
            details['open_queries'] = {'rate': oq_rate, 'deduction': deduction}

        # Non-conformant data penalty
        non_conformant = patient_data.get('non_conformant_crfs', 0)
        if total_crfs > 0:
            nc_rate = min(non_conformant / total_crfs, 1.0)
            deduction = self.weights.non_conformant_data * nc_rate * 100
            deductions += deduction
            details['non_conformant'] = {'rate': nc_rate, 'deduction': deduction}

        # Uncoded terms penalty
        uncoded = patient_data.get('uncoded_terms', 0)
        total_coded = patient_data.get('total_coded_terms', 1)
        if total_coded > 0:
            uc_rate = min(uncoded / total_coded, 1.0)
            deduction = self.weights.uncoded_terms * uc_rate * 100
            deductions += deduction
            details['uncoded_terms'] = {'rate': uc_rate, 'deduction': deduction}

        # Lab issues penalty
        lab_issues = patient_data.get('lab_issues', 0)
        lab_tests = patient_data.get('total_lab_tests', 1)
        if lab_tests > 0:
            li_rate = min(lab_issues / lab_tests, 1.0)
            deduction = self.weights.lab_issues * li_rate * 100
            deductions += deduction
            details['lab_issues'] = {'rate': li_rate, 'deduction': deduction}

        # SAE discrepancies - CRITICAL
        sae_issues = patient_data.get('sae_discrepancies', 0)
        if sae_issues > 0:
            deduction = self.weights.sae_discrepancies * min(sae_issues * 0.25, 1.0) * 100
            deductions += deduction
            details['sae_discrepancies'] = {'count': sae_issues, 'deduction': deduction}

        # Unsigned CRFs penalty
        unsigned = patient_data.get('unsigned_crfs', 0)
        if total_crfs > 0:
            us_rate = min(unsigned / total_crfs, 1.0)
            deduction = self.weights.unsigned_crfs * us_rate * 100
            deductions += deduction
            details['unsigned_crfs'] = {'rate': us_rate, 'deduction': deduction}

        # SDV verification penalty
        unverified = patient_data.get('unverified_sdv', 0)
        sdv_required = patient_data.get('sdv_required', 1)
        if sdv_required > 0:
            uv_rate = min(unverified / sdv_required, 1.0)
            deduction = self.weights.unverified_sdv * uv_rate * 100
            deductions += deduction
            details['unverified_sdv'] = {'rate': uv_rate, 'deduction': deduction}

        dqi_score = max(0, 100 - deductions)

        return {
            'dqi_score': round(dqi_score, 2),
            'status': self._get_status(dqi_score),
            'deductions': round(deductions, 2),
            'details': details,
            'is_clean': dqi_score >= 95
        }

    def calculate_site_dqi(self, patients: List[Dict]) -> Dict:
        """Calculate aggregated DQI for a site"""
        if not patients:
            return {'dqi_score': 0, 'status': 'No Data', 'patient_count': 0}

        patient_dqis = [self.calculate_patient_dqi(p)['dqi_score'] for p in patients]

        avg_dqi = np.mean(patient_dqis)
        min_dqi = np.min(patient_dqis)
        clean_patients = sum(1 for d in patient_dqis if d >= 95)

        return {
            'dqi_score': round(avg_dqi, 2),
            'min_patient_dqi': round(min_dqi, 2),
            'status': self._get_status(avg_dqi),
            'patient_count': len(patients),
            'clean_patients': clean_patients,
            'clean_rate': round(clean_patients / len(patients) * 100, 1)
        }

    def calculate_study_dqi(self, sites: Dict[str, List[Dict]]) -> Dict:
        """Calculate overall study DQI"""
        site_dqis = {}
        all_patients = []

        for site_id, patients in sites.items():
            site_dqis[site_id] = self.calculate_site_dqi(patients)
            all_patients.extend(patients)

        if not all_patients:
            return {'dqi_score': 0, 'status': 'No Data'}

        overall_dqi = np.mean([s['dqi_score'] for s in site_dqis.values()])

        # Identify high-risk sites (bottom 20%)
        sorted_sites = sorted(site_dqis.items(), key=lambda x: x[1]['dqi_score'])
        high_risk_count = max(1, len(sorted_sites) // 5)
        high_risk_sites = sorted_sites[:high_risk_count]

        return {
            'dqi_score': round(overall_dqi, 2),
            'status': self._get_status(overall_dqi),
            'total_patients': len(all_patients),
            'total_sites': len(sites),
            'site_scores': site_dqis,
            'high_risk_sites': [s[0] for s in high_risk_sites],
            'ready_for_submission': overall_dqi >= 90
        }

    def _get_status(self, score: float) -> str:
        """Classify DQI score into status categories"""
        if score >= 95:
            return 'Excellent'
        elif score >= 85:
            return 'Good'
        elif score >= 70:
            return 'Needs Attention'
        elif score >= 50:
            return 'At Risk'
        else:
            return 'Critical'


class ClinicalDataIntegrator:
    """
    Integrates clinical trial data from multiple sources into a unified view
    """

    def __init__(self, data_path: str):
        self.data_path = data_path
        self.dqi_calculator = DataQualityIndex()

    def load_study_data(self, study_folder: str) -> Dict:
        """Load and integrate all data sources for a study"""
        study_path = os.path.join(self.data_path, study_folder)
        files = os.listdir(study_path)

        integrated_data = {
            'patients': {},
            'sites': {},
            'summary': {}
        }

        # Load EDC Metrics (main patient data)
        edc_file = [f for f in files if 'EDC_Metrics' in f]
        if edc_file:
            self._load_edc_metrics(os.path.join(study_path, edc_file[0]), integrated_data)

        # Load Missing Visits
        visit_file = [f for f in files if 'Visit' in f and 'Projection' in f]
        if visit_file:
            self._load_missing_visits(os.path.join(study_path, visit_file[0]), integrated_data)

        # Load Missing Pages
        pages_file = [f for f in files if 'Missing_Pages' in f]
        if pages_file:
            self._load_missing_pages(os.path.join(study_path, pages_file[0]), integrated_data)

        # Load Lab Issues
        lab_file = [f for f in files if 'Lab_Name' in f or 'Missing_Lab' in f]
        if lab_file:
            self._load_lab_issues(os.path.join(study_path, lab_file[0]), integrated_data)

        # Load Coding Status
        medra_file = [f for f in files if 'MedDRA' in f]
        if medra_file:
            self._load_coding_status(os.path.join(study_path, medra_file[0]), integrated_data)

        return integrated_data

    def _load_edc_metrics(self, filepath: str, data: Dict):
        """Load EDC metrics and extract patient-level data"""
        try:
            df = pd.read_excel(filepath, sheet_name='Subject Level Metrics', header=None, skiprows=4)

            for _, row in df.iterrows():
                patient_id = str(row[4]) if pd.notna(row[4]) else None
                if not patient_id:
                    continue

                site_id = str(row[3]) if pd.notna(row[3]) else 'Unknown'

                data['patients'][patient_id] = {
                    'patient_id': patient_id,
                    'site_id': site_id,
                    'region': str(row[1]) if pd.notna(row[1]) else 'Unknown',
                    'country': str(row[2]) if pd.notna(row[2]) else 'Unknown',
                    'status': str(row[6]) if pd.notna(row[6]) else 'Unknown',
                    'expected_visits': int(row[16]) if pd.notna(row[16]) else 0,
                    'total_pages': int(row[17]) if pd.notna(row[17]) else 0,
                    'non_conformant_crfs': int(row[18]) if pd.notna(row[18]) else 0,
                    'total_crfs': int(row[19]) if pd.notna(row[19]) else 0,
                    'missing_visits': 0,
                    'missing_pages': 0,
                    'open_queries': 0,
                    'lab_issues': 0,
                    'uncoded_terms': 0,
                    'sae_discrepancies': 0
                }

                if site_id not in data['sites']:
                    data['sites'][site_id] = []
                data['sites'][site_id].append(patient_id)

        except Exception as e:
            print(f"Error loading EDC metrics: {e}")

    def _load_missing_visits(self, filepath: str, data: Dict):
        """Load missing visits data"""
        try:
            df = pd.read_excel(filepath)
            for _, row in df.iterrows():
                patient_id = str(row.get('Subject', row.iloc[2])) if len(row) > 2 else None
                if patient_id and patient_id in data['patients']:
                    data['patients'][patient_id]['missing_visits'] += 1
        except Exception as e:
            print(f"Error loading missing visits: {e}")

    def _load_missing_pages(self, filepath: str, data: Dict):
        """Load missing pages data"""
        try:
            df = pd.read_excel(filepath)
            patient_col = 'SubjectName' if 'SubjectName' in df.columns else df.columns[3]
            for _, row in df.iterrows():
                patient_id = str(row[patient_col])
                if patient_id in data['patients']:
                    data['patients'][patient_id]['missing_pages'] += 1
        except Exception as e:
            print(f"Error loading missing pages: {e}")

    def _load_lab_issues(self, filepath: str, data: Dict):
        """Load lab issues data"""
        try:
            df = pd.read_excel(filepath)
            patient_col = 'Subject' if 'Subject' in df.columns else df.columns[2]
            for _, row in df.iterrows():
                patient_id = str(row[patient_col])
                if patient_id in data['patients']:
                    data['patients'][patient_id]['lab_issues'] += 1
        except Exception as e:
            print(f"Error loading lab issues: {e}")

    def _load_coding_status(self, filepath: str, data: Dict):
        """Load coding status data"""
        try:
            df = pd.read_excel(filepath)
            if 'Coding Status' in df.columns and 'Subject' in df.columns:
                uncoded = df[df['Coding Status'] == 'UnCoded Term']
                for _, row in uncoded.iterrows():
                    patient_id = str(row['Subject'])
                    if patient_id in data['patients']:
                        data['patients'][patient_id]['uncoded_terms'] += 1
        except Exception as e:
            print(f"Error loading coding status: {e}")

    def calculate_all_dqi(self, integrated_data: Dict) -> Dict:
        """Calculate DQI for all patients and aggregate"""
        patient_dqis = {}

        for patient_id, patient_data in integrated_data['patients'].items():
            patient_dqis[patient_id] = self.dqi_calculator.calculate_patient_dqi(patient_data)

        # Organize by site for site-level DQI
        sites_data = {}
        for site_id, patient_ids in integrated_data['sites'].items():
            sites_data[site_id] = [integrated_data['patients'][pid] for pid in patient_ids if pid in integrated_data['patients']]

        study_dqi = self.dqi_calculator.calculate_study_dqi(sites_data)

        return {
            'patient_dqis': patient_dqis,
            'study_dqi': study_dqi
        }


if __name__ == "__main__":
    # Example usage
    base_path = os.path.join(os.path.dirname(__file__), "data")

    integrator = ClinicalDataIntegrator(base_path)

    # Process Study 1 as example
    study_data = integrator.load_study_data("Study 1_CPID_Input Files - Anonymization")
    results = integrator.calculate_all_dqi(study_data)

    print("\n" + "="*60)
    print("CLINICALFLOW AI - DATA QUALITY INDEX RESULTS")
    print("="*60)
    print(f"\nStudy DQI Score: {results['study_dqi']['dqi_score']}")
    print(f"Status: {results['study_dqi']['status']}")
    print(f"Total Patients: {results['study_dqi']['total_patients']}")
    print(f"Total Sites: {results['study_dqi']['total_sites']}")
    print(f"Ready for Submission: {results['study_dqi']['ready_for_submission']}")
    print(f"\nHigh Risk Sites: {results['study_dqi']['high_risk_sites']}")
