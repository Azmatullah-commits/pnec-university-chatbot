# PNEC University Information Chatbot

## Introduction
The PNEC University Information Chatbot is a student project developed to help students find information about Pakistan Navy Engineering College (PNEC). It will provide answers to common questions related to departments, academic programmes, admissions, contacts and student facilities.

The project uses Python, Artificial Intelligence and Data Structures and Algorithms (DSA) to build a simple and useful chatbot.

## Problem Statement
Students sometimes face difficulty finding university information because it is available across different pages and documents. This chatbot aims to make finding common information easier through a single platform.

## Main Features
- Answer common questions about PNEC.
- Search information from a stored dataset.
- Identify the category of a user's question.
- Display relevant answers.
- Handle questions that are not available in the dataset.
- Upload a document image and get simple explanations of visible form fields.

### Document image helper
In the Streamlit app, upload a clear JPEG, PNG, or WebP image (up to 10 MB)
and select **Explain this document**. Gemini reads the visible fields and
explains what information each one asks for, using simple language and
generic examples where helpful. Blurry or unclear text should be checked
with the relevant PNEC office.

The image is sent to Google's Gemini API for analysis. Avoid uploading
documents containing private information unless you have permission.

## Technologies Used
- Python
- Pandas
- Scikit-learn
- Streamlit
- CSV Dataset
- Visual Studio Code
- Git and GitHub

## AI and DSA Concepts
**Artificial Intelligence:**
- Naive Bayes Classification
- Question Category Prediction

**Data Structures and Algorithms:**
- Lists and Arrays
- Dictionaries
- Searching
- Sorting

## Dataset
The project uses a CSV file containing questions, answers, categories and source links related to PNEC.

## Team Members
| Name | Roll Number |
|---|---|
| Azmatullah | 546014 |
| Saim Iqbal | 573559 |
| Muhammad Umar | 545034 |

## How to Run the Project
1. Clone this repository.
2. Install the required Python libraries.
3. Run the Streamlit app:

```bash
streamlit run app.py
```

To use the terminal chatbot instead, run `python main.py`.

## Project Status
Currently under development. More features will be added as the project progresses.
