"""Demo data for the catalogue, and the command that loads it.

    python -m app.seed            # fill an empty catalogue, do nothing otherwise
    python -m app.seed --reset    # empty it first, then fill it

Everything here is invented. The institutions, people, addresses and contact
details do not describe real organisations or real researchers; the cities and
instrument models are real so that the data reads plausibly and the map has
somewhere to put a pin.

The dataset is declarative. An institution owns instruments and employs
researchers, and offers analyses that state which of its own instruments they
use, which organisms they detect and which of its own researchers perform them.
Those statements are the point of the catalogue, so the data deliberately
includes loose ends too: instruments nobody has linked to an offering, organisms
nothing yet detects, and an offering with no target organisms at all.
"""

from __future__ import annotations

import argparse
import os

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.modules.catalog.models import (
    AnalysisType,
    Institution,
    InstitutionAnalysis,
    InstitutionAnalysisInstrument,
    InstitutionAnalysisResearcher,
    InstitutionAnalysisTarget,
    InstitutionInstrument,
    InstrumentCatalogEntry,
    InstrumentType,
    Microorganism,
    Researcher,
)
from app.modules.catalog.service import link_analysis_instrument, link_analysis_researcher

CATALOG_MODELS = (Institution, InstrumentType, AnalysisType, Microorganism, Researcher)

INSTRUMENT_TYPES: list[tuple[str, str]] = [
    (
        "Real-Time PCR System",
        "Thermal cycler with fluorescence detection, for quantifying a nucleic acid "
        "target as it amplifies.",
    ),
    (
        "Mass Spectrometer",
        "Ionises a sample and sorts the ions by mass to charge ratio to identify and "
        "quantify what is in it.",
    ),
    (
        "Next-Generation Sequencer",
        "Reads millions of DNA or RNA fragments in parallel.",
    ),
    (
        "Flow Cytometer",
        "Counts and characterises cells in suspension by light scatter and fluorescence.",
    ),
    (
        "High-Performance Liquid Chromatograph",
        "Separates the compounds of a liquid mixture by pushing it through a column "
        "under high pressure.",
    ),
    (
        "Electron Microscope",
        "Images specimens with a beam of electrons, resolving detail far below the "
        "limit of light.",
    ),
    (
        "Confocal Microscope",
        "Fluorescence microscope that rejects out-of-focus light, so a specimen can be "
        "imaged slice by slice.",
    ),
    (
        "Gas Chromatograph",
        "Separates volatile compounds carried through a column by an inert gas.",
    ),
    (
        "Automated Nucleic Acid Extractor",
        "Robotic platform that purifies DNA and RNA from batches of samples "
        "reproducibly.",
    ),
    (
        "Microplate Reader",
        "Measures absorbance, fluorescence or luminescence well by well across a plate.",
    ),
]

ANALYSIS_TYPES: list[tuple[str, str]] = [
    ("Real-Time PCR Detection", "Detects and quantifies a target sequence in a sample."),
    (
        "Whole Genome Sequencing",
        "Reads the complete genome of an isolate, for typing and variant calling.",
    ),
    (
        "Proteomics by Mass Spectrometry",
        "Identifies and quantifies the proteins present in a complex sample.",
    ),
    ("Flow Cytometry", "Phenotypes cell populations by surface and intracellular markers."),
    ("HPLC Compound Analysis", "Separates and quantifies small molecules in a liquid sample."),
    ("Electron Microscopy", "Images the ultrastructure of cells, tissues and particles."),
    ("Confocal Imaging", "Localises fluorescent markers within cells and tissue sections."),
    (
        "Antimicrobial Susceptibility Testing",
        "Determines which antimicrobials inhibit an isolate, and at what concentration.",
    ),
    (
        "16S rRNA Community Profiling",
        "Describes a bacterial community by sequencing a conserved marker gene.",
    ),
    (
        "ELISA Serology",
        "Measures antibodies or antigens in serum with an enzyme-linked immunoassay.",
    ),
]

# (scientific name, common name)
MICROORGANISMS: list[tuple[str, str | None]] = [
    ("SARS-CoV-2", "COVID-19 virus"),
    ("Human cytomegalovirus", "CMV"),
    ("Influenza A virus", "Flu A"),
    ("Escherichia coli", "E. coli"),
    ("Listeria monocytogenes", None),
    ("Candida albicans", None),
    ("Staphylococcus aureus", "Golden staph"),
    ("Salmonella enterica", None),
    ("Mycobacterium tuberculosis", "Tubercle bacillus"),
    ("Campylobacter jejuni", None),
    ("Legionella pneumophila", "Legionnaires' disease bacterium"),
    ("Aspergillus fumigatus", None),
    ("Clostridioides difficile", "C. diff"),
    ("Pseudomonas aeruginosa", None),
    ("Xanthomonas campestris", "Black rot bacterium"),
    ("Botrytis cinerea", "Grey mould"),
]

# Each institution: the record, what it owns, who works there, and what it offers.
# An offering names only its own institution's instruments and researchers, which
# is the invariant the service layer enforces.
INSTITUTIONS: list[dict] = [
    {
        "key": "virology",
        "name": "Institute of Virology",
        "slug": "institute-of-virology",
        "description": "Viral diagnostics and genomic surveillance research center.",
        "address": "Bulevar despota Stefana 142",
        "city": "Belgrade",
        "country": "Serbia",
        "website": "https://example.org/virology",
        "contact_email": "contact.virology@example.org",
        "latitude": 44.8069,
        "longitude": 20.4744,
        "instruments": [
            (
                "pcr",
                "Real-Time PCR System",
                "QuantStudio 7",
                "Thermo Fisher Scientific",
                "QuantStudio 7 Flex",
            ),
            (
                "seq",
                "Next-Generation Sequencer",
                "MiSeq viral genomics platform",
                "Illumina",
                "MiSeq",
            ),
        ],
        "researchers": [
            ("lead", "Milica Petrovic", "Principal Investigator",
             "Respiratory virus diagnostics and molecular epidemiology."),
            ("genomics", "Nikola Ilic", "Genomics Specialist",
             "Viral genome assembly and variant surveillance."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Respiratory virus RT-PCR detection",
                "turnaround_days": 2,
                "instruments": ["pcr"],
                "targets": ["SARS-CoV-2", "Influenza A virus", "Human cytomegalovirus"],
                "researchers": {"lead": "lead", "genomics": "contributor"},
            },
            {
                "analysis_type": "Whole Genome Sequencing",
                "public_name": "Viral whole genome sequencing",
                "turnaround_days": 7,
                "instruments": ["seq"],
                "targets": ["SARS-CoV-2", "Influenza A virus"],
                "researchers": {"genomics": "lead"},
            },
        ],
    },
    {
        "key": "chemistry",
        "name": "Center for Analytical Chemistry",
        "slug": "center-for-analytical-chemistry",
        "description": "Analytical chemistry, proteomics and chromatography facility.",
        "address": "Trg Dositeja Obradovica 3",
        "city": "Novi Sad",
        "country": "Serbia",
        "website": "https://example.org/chemistry",
        "contact_email": "laboratory.chemistry@example.org",
        "latitude": 45.2452,
        "longitude": 19.8512,
        "instruments": [
            # Deliberately left unlinked: owning an instrument is not the same as
            # stating that an offering uses it.
            ("pcr", "Real-Time PCR System", "Shared PCR unit", "Bio-Rad", "CFX Opus 96"),
            (
                "ms",
                "Mass Spectrometer",
                "Q Exactive proteomics platform",
                "Thermo Fisher Scientific",
                "Q Exactive Plus",
            ),
            (
                "hplc",
                "High-Performance Liquid Chromatograph",
                "Agilent analytical HPLC",
                "Agilent",
                "1260 Infinity II",
            ),
        ],
        "researchers": [
            ("lead", "Jelena Markovic", "Head of Proteomics",
             "Quantitative proteomics and mass spectrometry method development."),
            ("hplc", "Stefan Djordjevic", "Analytical Chemist",
             "Chromatographic separation of small molecules."),
        ],
        "offerings": [
            {
                "analysis_type": "Proteomics by Mass Spectrometry",
                "public_name": "Quantitative proteomics service",
                "turnaround_days": 10,
                "instruments": ["ms"],
                "researchers": {"lead": "lead"},
            },
            {
                "analysis_type": "HPLC Compound Analysis",
                "public_name": "Small molecule HPLC analysis",
                "turnaround_days": 5,
                "instruments": ["hplc"],
                "researchers": {"hplc": "lead"},
            },
        ],
    },
    {
        "key": "genetics",
        "name": "Institute of Molecular Genetics",
        "slug": "institute-of-molecular-genetics",
        "description": "Molecular diagnostics and high-throughput sequencing facility.",
        "address": "Vojvode Stepe 458",
        "city": "Belgrade",
        "country": "Serbia",
        "website": "https://example.org/genetics",
        "contact_email": "office.genetics@example.org",
        "latitude": 44.8206,
        "longitude": 20.46,
        "instruments": [
            ("pcr", "Real-Time PCR System", "CFX96 diagnostic platform", "Bio-Rad", "CFX96 Touch"),
            (
                "seq",
                "Next-Generation Sequencer",
                "NovaSeq production sequencer",
                "Illumina",
                "NovaSeq 6000",
            ),
        ],
        "researchers": [
            ("lead", "Ana Kovacevic", "Senior Research Associate",
             "Microbial genomics and molecular pathogen detection."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Molecular pathogen detection",
                "turnaround_days": 3,
                "instruments": ["pcr"],
                "targets": ["Human cytomegalovirus", "Candida albicans"],
                "researchers": {"lead": "lead"},
            },
            {
                "analysis_type": "Whole Genome Sequencing",
                "public_name": "Microbial whole genome sequencing",
                "turnaround_days": 12,
                "instruments": ["seq"],
                "targets": ["Escherichia coli", "Listeria monocytogenes", "Candida albicans"],
                "researchers": {"lead": "lead"},
            },
        ],
    },
    {
        "key": "veterinary",
        "name": "Faculty of Veterinary Medicine Core Facility",
        "slug": "veterinary-medicine-core-facility",
        "description": "Shared veterinary diagnostics and cell analysis facility.",
        "address": "Bulevar oslobodjenja 18",
        "city": "Belgrade",
        "country": "Serbia",
        "website": "https://example.org/veterinary",
        "contact_email": "core.veterinary@example.org",
        "latitude": 44.8021,
        "longitude": 20.4869,
        "instruments": [
            (
                "pcr",
                "Real-Time PCR System",
                "LightCycler veterinary diagnostics",
                "Roche",
                "LightCycler 480 II",
            ),
            (
                "flow",
                "Flow Cytometer",
                "CytoFLEX cell analysis system",
                "Beckman Coulter",
                "CytoFLEX S",
            ),
        ],
        "researchers": [
            ("lead", "Marko Stankovic", "Veterinary Diagnostician",
             "Veterinary pathogen panels and immune cell phenotyping."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Veterinary pathogen RT-PCR panel",
                "turnaround_days": 2,
                "instruments": ["pcr"],
                "targets": ["Influenza A virus", "Escherichia coli"],
                "availability": "limited",
                "researchers": {"lead": "contact"},
            },
            {
                "analysis_type": "Flow Cytometry",
                "public_name": "Veterinary immune cell phenotyping",
                "turnaround_days": 4,
                "instruments": ["flow"],
                "researchers": {"lead": "lead"},
            },
        ],
    },
    {
        "key": "environment",
        "name": "Environmental Research Center",
        "slug": "environmental-research-center",
        "description": "Environmental microbiology and contaminant analysis laboratory.",
        "address": "Univerzitetski trg 2",
        "city": "Nis",
        "country": "Serbia",
        "website": "https://example.org/environment",
        "contact_email": "lab.environment@example.org",
        "latitude": 43.3247,
        "longitude": 21.9033,
        "instruments": [
            (
                "hplc",
                "High-Performance Liquid Chromatograph",
                "Prominence environmental HPLC",
                "Shimadzu",
                "Prominence-i LC-2030C",
            ),
            (
                "em",
                "Electron Microscope",
                "JEM microbial imaging platform",
                "JEOL",
                "JEM-1400 Plus",
            ),
        ],
        "researchers": [
            ("lead", "Ivana Nikolic", "Environmental Microbiologist",
             "Environmental contaminants and microbial ultrastructure imaging."),
        ],
        "offerings": [
            {
                "analysis_type": "HPLC Compound Analysis",
                "public_name": "Environmental contaminant analysis",
                "turnaround_days": 6,
                "instruments": ["hplc"],
                "researchers": {"lead": "lead"},
            },
            {
                "analysis_type": "Electron Microscopy",
                "public_name": "Microbial ultrastructure imaging",
                "turnaround_days": 8,
                "instruments": ["em"],
                "targets": ["Escherichia coli", "Listeria monocytogenes"],
                "researchers": {"lead": "lead"},
            },
        ],
    },
    {
        "key": "food",
        "name": "Institute of Food Safety and Quality",
        "slug": "institute-of-food-safety-and-quality",
        "description": "Food microbiology, residue analysis and shelf-life testing.",
        "address": "Bulevar cara Lazara 1",
        "city": "Novi Sad",
        "country": "Serbia",
        "website": "https://example.org/food-safety",
        "contact_email": "office.food@example.org",
        "latitude": 45.2516,
        "longitude": 19.8369,
        "instruments": [
            (
                "pcr",
                "Real-Time PCR System",
                "Food pathogen PCR platform",
                "Thermo Fisher Scientific",
                "QuantStudio 5",
            ),
            (
                "hplc",
                "High-Performance Liquid Chromatograph",
                "Agilent food contaminant HPLC",
                "Agilent",
                "1290 Infinity II",
            ),
            (
                "gc",
                "Gas Chromatograph",
                "Trace residue analyser",
                "Thermo Fisher Scientific",
                "TRACE 1310",
            ),
        ],
        "researchers": [
            ("micro", "Dragana Vukovic", "Head of Food Microbiology",
             "Detection of foodborne pathogens along the production chain."),
            ("residue", "Petar Lazic", "Residue Analyst",
             "Veterinary drug and pesticide residues in food of animal origin."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Foodborne pathogen screening",
                "turnaround_days": 3,
                "instruments": ["pcr"],
                "targets": [
                    "Listeria monocytogenes",
                    "Salmonella enterica",
                    "Campylobacter jejuni",
                ],
                "researchers": {"micro": "lead"},
            },
            {
                "analysis_type": "HPLC Compound Analysis",
                "public_name": "Veterinary drug residue analysis",
                "turnaround_days": 7,
                "instruments": ["hplc", "gc"],
                "researchers": {"residue": "lead", "micro": "contact"},
            },
        ],
    },
    {
        "key": "clinical",
        "name": "Clinical Microbiology Laboratory Vojvodina",
        "slug": "clinical-microbiology-laboratory-vojvodina",
        "description": "Hospital microbiology, molecular diagnostics and resistance monitoring.",
        "address": "Hajduk Veljkova 1",
        "city": "Novi Sad",
        "country": "Serbia",
        "website": "https://example.org/clinical-microbiology",
        "contact_email": "lab.clinical@example.org",
        "latitude": 45.246,
        "longitude": 19.852,
        "instruments": [
            ("pcr", "Real-Time PCR System", "Clinical PCR workstation", "Roche", "LightCycler 96"),
            (
                "extractor",
                "Automated Nucleic Acid Extractor",
                "MagNA Pure extraction robot",
                "Roche",
                "MagNA Pure 24",
            ),
            (
                "reader",
                "Microplate Reader",
                "Multiskan susceptibility reader",
                "Thermo Fisher Scientific",
                "Multiskan SkyHigh",
            ),
        ],
        "researchers": [
            ("clinical", "Jovana Simic", "Clinical Microbiologist",
             "Antimicrobial resistance in hospital-acquired infections."),
            ("molecular", "Bojan Maric", "Molecular Diagnostics Lead",
             "Multiplex molecular panels for respiratory and enteric infections."),
        ],
        "offerings": [
            {
                "analysis_type": "Antimicrobial Susceptibility Testing",
                "public_name": "Clinical isolate susceptibility panel",
                "turnaround_days": 2,
                "instruments": ["reader"],
                "targets": [
                    "Staphylococcus aureus",
                    "Escherichia coli",
                    "Pseudomonas aeruginosa",
                    "Clostridioides difficile",
                ],
                "researchers": {"clinical": "lead"},
            },
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Respiratory panel PCR",
                "turnaround_days": 1,
                "instruments": ["pcr", "extractor"],
                "targets": ["SARS-CoV-2", "Influenza A virus"],
                "researchers": {"molecular": "lead", "clinical": "contributor"},
            },
        ],
    },
    {
        "key": "plants",
        "name": "Institute for Plant Protection",
        "slug": "institute-for-plant-protection",
        "description": "Phytopathology, crop disease diagnostics and host-pathogen imaging.",
        "address": "Banatska 33",
        "city": "Belgrade",
        "country": "Serbia",
        "website": "https://example.org/plant-protection",
        "contact_email": "office.plants@example.org",
        "latitude": 44.843,
        "longitude": 20.4012,
        "instruments": [
            ("pcr", "Real-Time PCR System", "Phytopathogen PCR system", "Bio-Rad", "CFX96 Touch"),
            ("confocal", "Confocal Microscope", "LSM plant imaging platform", "Zeiss", "LSM 900"),
        ],
        "researchers": [
            ("patho", "Nevena Pavlovic", "Plant Pathologist",
             "Bacterial and fungal diseases of field and orchard crops."),
            ("imaging", "Aleksandar Ristic", "Imaging Specialist",
             "Confocal imaging of plant tissue colonisation."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Plant pathogen detection",
                "turnaround_days": 4,
                "instruments": ["pcr"],
                "targets": ["Xanthomonas campestris", "Botrytis cinerea"],
                "researchers": {"patho": "lead"},
            },
            {
                "analysis_type": "Confocal Imaging",
                "public_name": "Host-pathogen interaction imaging",
                "turnaround_days": 10,
                "instruments": ["confocal"],
                "targets": ["Botrytis cinerea"],
                "researchers": {"imaging": "lead", "patho": "contributor"},
            },
        ],
    },
    {
        "key": "imaging",
        "name": "Center for Biomedical Imaging",
        "slug": "center-for-biomedical-imaging",
        "description": "Shared microscopy and cytometry facility for biomedical research.",
        "address": "Svetozara Markovica 69",
        "city": "Kragujevac",
        "country": "Serbia",
        "website": "https://example.org/biomedical-imaging",
        "contact_email": "core.imaging@example.org",
        "latitude": 44.0128,
        "longitude": 20.9114,
        "instruments": [
            (
                "confocal",
                "Confocal Microscope",
                "Stellaris confocal platform",
                "Leica",
                "Stellaris 5",
            ),
            (
                "em",
                "Electron Microscope",
                "Talos transmission microscope",
                "Thermo Fisher Scientific",
                "Talos L120C",
            ),
            (
                "flow",
                "Flow Cytometer",
                "Attune cell analyser",
                "Thermo Fisher Scientific",
                "Attune NxT",
            ),
        ],
        "researchers": [
            ("head", "Tijana Maksimovic", "Head of Imaging",
             "Fluorescence and electron imaging of infected tissue."),
            ("cyto", "Luka Djuric", "Cytometry Specialist",
             "Multicolour panel design for immune phenotyping."),
        ],
        "offerings": [
            {
                "analysis_type": "Confocal Imaging",
                "public_name": "Fluorescence tissue imaging",
                "turnaround_days": 8,
                "instruments": ["confocal"],
                "researchers": {"head": "lead"},
            },
            {
                "analysis_type": "Electron Microscopy",
                "public_name": "Ultrastructural pathology imaging",
                "turnaround_days": 12,
                "instruments": ["em"],
                "targets": ["Aspergillus fumigatus"],
                "researchers": {"head": "contact"},
            },
            {
                "analysis_type": "Flow Cytometry",
                "public_name": "Immune phenotyping panel",
                "turnaround_days": 5,
                "instruments": ["flow"],
                "researchers": {"cyto": "lead"},
            },
        ],
    },
    {
        "key": "water",
        "name": "National Reference Laboratory for Water Microbiology",
        "slug": "national-reference-laboratory-for-water-microbiology",
        "description": "Drinking and recreational water microbiology, reference testing.",
        "address": "Vojvode Tankosica 15",
        "city": "Nis",
        "country": "Serbia",
        "website": "https://example.org/water-microbiology",
        "contact_email": "reference.water@example.org",
        "latitude": 43.318,
        "longitude": 21.896,
        "instruments": [
            ("pcr", "Real-Time PCR System", "Waterborne pathogen PCR", "Bio-Rad", "CFX Opus 96"),
            (
                "extractor",
                "Automated Nucleic Acid Extractor",
                "KingFisher water sample extractor",
                "Thermo Fisher Scientific",
                "KingFisher Flex",
            ),
            # Owned for routine enzymatic testing, which the catalogue does not
            # describe as an analysis type yet.
            (
                "reader",
                "Microplate Reader",
                "Enzymatic water testing reader",
                "BioTek",
                "Synergy LX",
            ),
        ],
        "researchers": [
            ("head", "Milan Tosic", "Water Microbiology Lead",
             "Reference methods for waterborne pathogen detection."),
            ("analyst", "Sanja Ilic", "Laboratory Analyst",
             "Routine sampling and nucleic acid extraction from water matrices."),
        ],
        "offerings": [
            {
                "analysis_type": "Real-Time PCR Detection",
                "public_name": "Waterborne pathogen screening",
                "turnaround_days": 3,
                "instruments": ["pcr", "extractor"],
                "targets": ["Legionella pneumophila", "Escherichia coli", "Campylobacter jejuni"],
                "researchers": {"head": "lead", "analyst": "contributor"},
            },
        ],
    },
    {
        "key": "soil",
        "name": "Institute of Soil Microbiology",
        "slug": "institute-of-soil-microbiology",
        "description": "Soil community ecology, metagenomics and isolate characterisation.",
        "address": "Trg Lazara Neseica 1",
        "city": "Subotica",
        "country": "Serbia",
        "website": "https://example.org/soil-microbiology",
        "contact_email": "office.soil@example.org",
        "latitude": 46.1,
        "longitude": 19.665,
        "instruments": [
            (
                "seq",
                "Next-Generation Sequencer",
                "MiSeq soil community sequencer",
                "Illumina",
                "MiSeq",
            ),
            (
                "extractor",
                "Automated Nucleic Acid Extractor",
                "PowerSoil extraction robot",
                "Qiagen",
                "QIAcube HT",
            ),
        ],
        "researchers": [
            ("ecology", "Vesna Popov", "Soil Ecologist",
             "Microbial community structure under different land use."),
            ("bioinf", "Marko Zivanovic", "Bioinformatician",
             "Metagenomic assembly and taxonomic assignment."),
        ],
        "offerings": [
            {
                "analysis_type": "16S rRNA Community Profiling",
                "public_name": "Soil bacterial community profiling",
                "turnaround_days": 15,
                "instruments": ["seq", "extractor"],
                "targets": ["Pseudomonas aeruginosa"],
                "researchers": {"ecology": "lead", "bioinf": "contributor"},
            },
            {
                "analysis_type": "Whole Genome Sequencing",
                "public_name": "Environmental isolate genome sequencing",
                "turnaround_days": 14,
                "instruments": ["seq"],
                "targets": ["Escherichia coli", "Pseudomonas aeruginosa"],
                "researchers": {"bioinf": "lead"},
            },
        ],
    },
    {
        "key": "pharmacy",
        "name": "Faculty of Pharmacy Analytical Core",
        "slug": "faculty-of-pharmacy-analytical-core",
        "description": "Pharmaceutical analysis, metabolite profiling and assay development.",
        "address": "Vojvode Stepe 450",
        "city": "Belgrade",
        "country": "Serbia",
        "website": "https://example.org/pharmacy-core",
        "contact_email": "core.pharmacy@example.org",
        "latitude": 44.782,
        "longitude": 20.476,
        "instruments": [
            (
                "ms",
                "Mass Spectrometer",
                "Orbitrap metabolite platform",
                "Thermo Fisher Scientific",
                "Orbitrap Exploris 120",
            ),
            (
                "hplc",
                "High-Performance Liquid Chromatograph",
                "Nexera purity HPLC",
                "Shimadzu",
                "Nexera X3",
            ),
            (
                "reader",
                "Microplate Reader",
                "SpectraMax assay reader",
                "Molecular Devices",
                "SpectraMax iD3",
            ),
        ],
        "researchers": [
            ("head", "Katarina Milos", "Head of Analytical Core",
             "Separation science and method validation for medicines."),
            ("ms", "Filip Jovic", "Mass Spectrometry Specialist",
             "Metabolite identification and drug-protein interaction studies."),
            ("assay", "Ana Radic", "Assay Development Scientist",
             "Immunoassay design and validation for serological testing."),
        ],
        "offerings": [
            {
                "analysis_type": "Proteomics by Mass Spectrometry",
                "public_name": "Drug-protein binding proteomics",
                "turnaround_days": 12,
                "instruments": ["ms"],
                "researchers": {"ms": "lead", "head": "contributor"},
            },
            {
                "analysis_type": "HPLC Compound Analysis",
                "public_name": "Pharmaceutical purity analysis",
                "turnaround_days": 6,
                "instruments": ["hplc"],
                "researchers": {"head": "lead"},
            },
            {
                "analysis_type": "ELISA Serology",
                "public_name": "Immunoassay development service",
                "turnaround_days": 9,
                "instruments": ["reader"],
                "targets": ["SARS-CoV-2", "Human cytomegalovirus"],
                "researchers": {"assay": "lead"},
            },
        ],
    },
]


def is_empty(db: Session) -> bool:
    """True when no catalog record exists yet, so a seed cannot collide."""
    return all(db.scalar(select(model.id).limit(1)) is None for model in CATALOG_MODELS)


def _contact(full_name: str) -> str:
    first, _, last = full_name.partition(" ")
    return f"{first[0].lower()}.{last.lower().replace(' ', '')}@example.org"


def reset_catalog(db: Session) -> int:
    """Empty the catalogue, children first. Returns how many rows went."""
    removed = 0
    # Link rows first: the composite foreign keys mean they cannot outlive either
    # side, and deleting them explicitly keeps the order obvious.
    for model in (
        InstitutionAnalysisInstrument,
        InstitutionAnalysisTarget,
        InstitutionAnalysisResearcher,
        InstitutionAnalysis,
        InstitutionInstrument,
        InstrumentCatalogEntry,
        Researcher,
        Institution,
        InstrumentType,
        AnalysisType,
        Microorganism,
    ):
        removed += db.execute(delete(model)).rowcount or 0
    db.flush()
    return removed


def seed_catalog(db: Session) -> str:
    """Populate an empty catalogue and report what happened."""
    if not is_empty(db):
        return "Seed skipped: the catalog already contains data."

    instrument_types = {
        name: InstrumentType(name=name, description=description)
        for name, description in INSTRUMENT_TYPES
    }
    analysis_types = {
        name: AnalysisType(name=name, description=description)
        for name, description in ANALYSIS_TYPES
    }
    microorganisms = {
        scientific: Microorganism(scientific_name=scientific, common_name=common)
        for scientific, common in MICROORGANISMS
    }
    db.add_all(
        [*instrument_types.values(), *analysis_types.values(), *microorganisms.values()]
    )
    db.flush()

    counts = {"institutions": 0, "instruments": 0, "researchers": 0, "offerings": 0}

    for spec in INSTITUTIONS:
        institution = Institution(
            name=spec["name"],
            slug=spec["slug"],
            description=spec["description"],
            address=spec["address"],
            city=spec["city"],
            country=spec["country"],
            website=spec["website"],
            contact_email=spec["contact_email"],
            latitude=spec["latitude"],
            longitude=spec["longitude"],
            status="active",
        )
        db.add(institution)
        db.flush()
        counts["institutions"] += 1

        instruments: dict[str, InstitutionInstrument] = {}
        for key, type_name, display_name, manufacturer, model in spec["instruments"]:
            unit = InstitutionInstrument(
                institution_id=institution.id,
                instrument_type_id=instrument_types[type_name].id,
                display_name=display_name,
                manufacturer=manufacturer,
                model=model,
                status="operational",
            )
            db.add(unit)
            db.flush()
            instruments[key] = unit
            counts["instruments"] += 1

        people: dict[str, Researcher] = {}
        for key, full_name, title, expertise in spec["researchers"]:
            person = Researcher(
                institution_id=institution.id,
                full_name=full_name,
                title=title,
                email=_contact(full_name),
                # Demo profiles must never impersonate a real ORCID account.
                orcid=None,
                expertise=expertise,
                status="active",
            )
            db.add(person)
            db.flush()
            people[key] = person
            counts["researchers"] += 1

        for offering_spec in spec["offerings"]:
            offering = InstitutionAnalysis(
                institution_id=institution.id,
                analysis_type_id=analysis_types[offering_spec["analysis_type"]].id,
                public_name=offering_spec["public_name"],
                turnaround_days=offering_spec["turnaround_days"],
                availability=offering_spec.get("availability", "available"),
            )
            db.add(offering)
            db.flush()
            counts["offerings"] += 1

            for key in offering_spec.get("instruments", []):
                link_analysis_instrument(
                    db, institution_analysis=offering, institution_instrument=instruments[key]
                )
            for target in offering_spec.get("targets", []):
                db.add(
                    InstitutionAnalysisTarget(
                        institution_analysis_id=offering.id,
                        microorganism_id=microorganisms[target].id,
                    )
                )
            for key, role in offering_spec.get("researchers", {}).items():
                link_analysis_researcher(
                    db, institution_analysis=offering, researcher=people[key], role=role
                )

    return (
        f"Seed completed: {counts['institutions']} institutions, "
        f"{counts['instruments']} instruments, {counts['researchers']} researchers, "
        f"{counts['offerings']} analysis offerings, "
        f"{len(microorganisms)} microorganisms, "
        f"{len(instrument_types)} instrument types and "
        f"{len(analysis_types)} analysis types."
    )


def seed(*, reset: bool = False) -> str:
    """Seed the configured database. Safe to run on every container start."""
    with SessionLocal.begin() as db:
        notes = []
        if reset:
            notes.append(f"Removed {reset_catalog(db)} existing records.")
        notes.append(seed_catalog(db))
        return "\n".join(notes)


def _unchanged_demo(institution: Institution, spec: dict, orcids: dict) -> bool:
    """Legacy seed lacks provenance: preserve every uncertain or modified record."""
    fields = (
        "name", "slug", "description", "address", "city", "country",
        "website", "contact_email", "latitude", "longitude",
    )
    if any(getattr(institution, field) != spec[field] for field in fields):
        return False
    if institution.status != "active" or institution.location_manual:
        return False
    units = {
        key: next((u for u in institution.instruments
                   if (u.instrument_type.name, u.display_name, u.manufacturer, u.model)
                   == (kind, name, manufacturer, model)
                   and u.status == "operational" and u.access_notes is None), None)
        for key, kind, name, manufacturer, model in spec["instruments"]
    }
    people = {
        key: next((p for p in institution.researchers
                   if (p.full_name, p.title, p.expertise, p.email)
                   == (name, title, expertise, _contact(name))
                   and p.status == "active" and not p.keywords
                   and p.orcid in (None, orcids[(spec["slug"], key)])), None)
        for key, name, title, expertise in spec["researchers"]
    }
    if (
        len(institution.instruments) != len(units)
        or len(institution.researchers) != len(people)
        or len(institution.analyses) != len(spec["offerings"])
        or any(unit is None for unit in units.values())
        or any(person is None for person in people.values())
    ):
        return False
    for expected in spec["offerings"]:
        analysis = next((a for a in institution.analyses
                         if a.analysis_type.name == expected["analysis_type"]), None)
        if (
            analysis is None
            or analysis.public_name != expected["public_name"]
            or analysis.turnaround_days != expected["turnaround_days"]
            or analysis.availability != expected.get("availability", "available")
            or analysis.description is not None
        ):
            return False
        if {
            (link.institution_instrument_id, link.usage) for link in analysis.instrument_links
        } != {(units[key].id, "required") for key in expected.get("instruments", [])}:
            return False
        if {link.microorganism.scientific_name for link in analysis.target_links} != set(
            expected.get("targets", [])
        ):
            return False
        if {
            (link.researcher_id, link.role) for link in analysis.researcher_links
        } != {(people[key].id, role) for key, role in expected.get("researchers", {}).items()}:
            return False
    return True


def cleanup_demo(
    db: Session, *, dry_run: bool = True, include_reference_data: bool = False,
    expected_report: dict | None = None, unused_reference_data: bool = False,
) -> dict:
    """Remove unchanged demo rows, optionally including unused exact seed references."""
    if include_reference_data and unused_reference_data:
        raise ValueError("Choose only one reference cleanup mode.")
    if not dry_run and db.get_bind().dialect.name == "postgresql":
        # Freeze writes during verification and deletion, never while prompting.
        db.execute(text("LOCK TABLE " + ", ".join(sorted(
            model.__tablename__ for model in (Institution, InstitutionInstrument,
                InstitutionAnalysis, Researcher, InstrumentType, AnalysisType, Microorganism,
                InstrumentCatalogEntry, InstitutionAnalysisTarget, InstitutionAnalysisInstrument,
                InstitutionAnalysisResearcher)
        )) + " IN SHARE ROW EXCLUSIVE MODE"))
        db.expire_all()
    specs = {spec["slug"]: spec for spec in INSTITUTIONS}
    candidates = list(db.scalars(select(Institution).where(Institution.slug.in_(specs))))
    orcids = {}
    serial = 0
    for spec in INSTITUTIONS:
        for key, *_ in spec["researchers"]:
            serial += 1
            orcids[(spec["slug"], key)] = f"0000-0002-{serial:04d}-0000"
    matched = [row for row in candidates if _unchanged_demo(row, specs[row.slug], orcids)]
    counts = {
        "institutions": len(matched),
        "instruments": sum(len(row.instruments) for row in matched),
        "researchers": sum(len(row.researchers) for row in matched),
        "analyses": sum(len(row.analyses) for row in matched),
        "instrument_links": sum(len(a.instrument_links) for r in matched for a in r.analyses),
        "target_links": sum(len(a.target_links) for r in matched for a in r.analyses),
        "researcher_links": sum(len(a.researcher_links) for r in matched for a in r.analyses),
    }
    # Legacy backfill copied demo instruments into the independent suggestion catalog.
    # Keep any suggestion used by a surviving unit, including modified demo institutions.
    def suggestion_key(kind: str, manufacturer: str | None, model: str | None) -> tuple:
        return (kind.strip().casefold(), (manufacturer or "").strip().casefold(),
                (model or "").strip().casefold())

    demo_keys = {
        suggestion_key(kind, manufacturer, model)
        for spec in INSTITUTIONS
        for _, kind, _, manufacturer, model in spec["instruments"]
        if manufacturer or model
    }
    matched_ids = {row.id for row in matched}
    surviving_keys = {
        suggestion_key(kind, unit.manufacturer, unit.model)
        for unit, kind in db.execute(
            select(InstitutionInstrument, InstrumentType.name)
            .join(InstrumentType, InstrumentType.id == InstitutionInstrument.instrument_type_id)
        )
        if unit.institution_id not in matched_ids
    }
    catalog_rows = list(db.execute(
        select(InstrumentCatalogEntry, InstrumentType.name)
        .join(InstrumentType, InstrumentType.id == InstrumentCatalogEntry.instrument_type_id)
    ))
    obsolete = [
        entry for entry, kind in catalog_rows
        if suggestion_key(kind, entry.manufacturer, entry.model) in demo_keys - surviving_keys
    ]
    counts["instrument_catalog"] = len(obsolete)
    if include_reference_data:
        expected_entries = {
            (manufacturer or "", kind, model or "")
            for spec in INSTITUTIONS
            for _, kind, _, manufacturer, model in spec["instruments"]
            if manufacturer or model
        }
        actual_entries = {
            (entry.manufacturer, kind, entry.model)
            for entry, kind in db.execute(
                select(InstrumentCatalogEntry, InstrumentType.name)
                .join(InstrumentType,
                      InstrumentType.id == InstrumentCatalogEntry.instrument_type_id)
            )
        }
        all_institutions = list(db.scalars(select(Institution.id)))
        if (
            len(matched) != len(INSTITUTIONS)
            or len(all_institutions) != len(matched)
            or {(r.name, r.description) for r in db.scalars(select(InstrumentType))}
                != set(INSTRUMENT_TYPES)
            or {(r.name, r.description) for r in db.scalars(select(AnalysisType))}
                != set(ANALYSIS_TYPES)
            or {(r.scientific_name, r.common_name, r.description)
                for r in db.scalars(select(Microorganism))}
                != {(name, common, None) for name, common in MICROORGANISMS}
            or not actual_entries.issubset(expected_entries)
        ):
            raise ValueError("Full demo cleanup refused: catalog differs from the seed snapshot.")
        counts.update(instrument_types=len(INSTRUMENT_TYPES), analysis_types=len(ANALYSIS_TYPES),
                      microorganisms=len(MICROORGANISMS), instrument_catalog=len(actual_entries))
    unused_types = []
    unused_analyses = []
    unused_organisms = []
    if unused_reference_data:
        surviving_units = list(db.scalars(select(InstitutionInstrument).where(
            InstitutionInstrument.institution_id.not_in(matched_ids)
        )))
        surviving_analyses = list(db.scalars(select(InstitutionAnalysis).where(
            InstitutionAnalysis.institution_id.not_in(matched_ids)
        )))
        obsolete_ids = {(entry.instrument_type_id, entry.manufacturer, entry.model)
                        for entry in obsolete}
        used_types = {unit.instrument_type_id for unit in surviving_units} | {
            entry.instrument_type_id for entry, _ in catalog_rows
            if (entry.instrument_type_id, entry.manufacturer, entry.model) not in obsolete_ids
        }
        used_analyses = {analysis.analysis_type_id for analysis in surviving_analyses}
        surviving_analysis_ids = {analysis.id for analysis in surviving_analyses}
        used_organisms = set(db.scalars(select(InstitutionAnalysisTarget.microorganism_id).where(
            InstitutionAnalysisTarget.institution_analysis_id.in_(surviving_analysis_ids)
        )))
        unused_types = [
            row for row in db.scalars(select(InstrumentType))
            if row.id not in used_types and (row.name, row.description) in INSTRUMENT_TYPES
        ]
        unused_analyses = [
            row for row in db.scalars(select(AnalysisType))
            if row.id not in used_analyses and (row.name, row.description) in ANALYSIS_TYPES
        ]
        unused_organisms = [
            row for row in db.scalars(select(Microorganism))
            if row.id not in used_organisms and row.description is None
            and (row.scientific_name, row.common_name) in MICROORGANISMS
        ]
        counts.update(instrument_types=len(unused_types), analysis_types=len(unused_analyses),
                      microorganisms=len(unused_organisms))
    report = {
        "counts": counts,
        "catalog_entries": sorted((r.instrument_type_id, r.manufacturer, r.model)
                                  for r in obsolete),
        "eligible": sorted(row.slug for row in matched),
        "preserved": sorted(row.slug for row in candidates if row not in matched),
        "shared_reference_data": ("remove verified seed snapshot" if include_reference_data
                                  else "shared types retained; unused demo suggestions removed"),
    }
    if unused_reference_data:
        report["shared_reference_data"] = "remove unused exact seed references"
        report["unused_reference_candidates"] = {
            "instrument_types": sorted((row.id, row.name) for row in unused_types),
            "analysis_types": sorted((row.id, row.name) for row in unused_analyses),
            "microorganisms": sorted((row.id, row.scientific_name) for row in unused_organisms),
        }
    if expected_report is not None and report != expected_report:
        raise ValueError("Catalog changed after preview; rerun the dry run before deleting.")
    if not dry_run:
        if include_reference_data:
            reset_catalog(db)
        else:
            for row in matched:
                db.delete(row)
            for entry in obsolete:
                db.delete(entry)
            db.flush()
            for row in [*unused_types, *unused_analyses, *unused_organisms]:
                db.delete(row)
            db.flush()
    return report


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="python -m app.seed",
        description="Fill the catalogue with demo data or selectively remove demo institutions.",
    )
    parser.add_argument("--reset", action="store_true", help="Reset disposable local catalogues.")
    parser.add_argument(
        "--demo-only", action="store_true", help="Remove unchanged seed institutions."
    )
    parser.add_argument("--dry-run", action="store_true", help="Preview cleanup without writes.")
    parser.add_argument(
        "--include-reference-data", action="store_true",
        help="Clear reference records only if the entire catalog matches the demo snapshot.",
    )
    parser.add_argument(
        "--unused-reference-data", action="store_true",
        help="Also remove exact seed reference rows unused by surviving records.",
    )
    parser.add_argument("--backup-verified", action="store_true", help="Confirm a verified backup.")
    args = parser.parse_args(argv)
    if args.include_reference_data and args.unused_reference_data:
        parser.error("Choose only one reference cleanup mode.")
    if args.demo_only:
        if args.reset:
            parser.error("--demo-only and --reset cannot be combined")
        with SessionLocal() as db:
            url = db.get_bind().url
            target = f"{url.host or 'local'}/{url.database or 'memory'}"
            print(f"Target database: {target}")
            preview = cleanup_demo(db, include_reference_data=args.include_reference_data,
                                   unused_reference_data=args.unused_reference_data)
            print(preview)
            db.rollback()  # Release preview locks before asking the operator.
            if args.dry_run:
                return
            if os.getenv("APP_SEED_ON_STARTUP", "false").strip().lower() in {
                "true", "1", "yes", "on",
            }:
                parser.error("Disable APP_SEED_ON_STARTUP before cleanup.")
            if not args.backup_verified:
                parser.error("A verified backup and --backup-verified are required.")
            if input(f"Type {target} to confirm: ") != target:
                parser.error("Confirmation did not match.")
            try:
                print(cleanup_demo(db, dry_run=False, expected_report=preview,
                                   include_reference_data=args.include_reference_data,
                                   unused_reference_data=args.unused_reference_data))
                db.commit()
            except ValueError as error:
                db.rollback()
                parser.error(str(error))
        return
    if (args.dry_run or args.backup_verified or args.include_reference_data
            or args.unused_reference_data):
        parser.error("Cleanup flags require --demo-only")
    print(seed(reset=args.reset))


if __name__ == "__main__":
    main()
