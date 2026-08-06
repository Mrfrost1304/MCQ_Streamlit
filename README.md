# MCQ Practice App

Install the dependencies and start the Streamlit app:

```powershell
python -m pip install -r requirements.txt
streamlit run app.py
```

The app reads all worksheets from `MCQ_Master_250.xlsx`. You can also upload another workbook from the sidebar, provided it has these columns: `Question Text`, `Answer Choice 1`, `Answer Choice 2`, and `Correct Answer`. Answer choices 3 and 4 are optional.
