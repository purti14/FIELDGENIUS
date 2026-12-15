# Optional Local ML Models

Place optional local ONNX models (`*.onnx`) in this directory if you want FIELDGENIUS to run local ML predictions alongside OpenCV baseline visual indicators.

When this folder contains no `.onnx` files, FIELDGENIUS clearly reports `No local ML model installed` and runs OpenCV baseline visual indicators without fabricating ML predictions.
