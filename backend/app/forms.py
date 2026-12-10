"""Server-side validation (second layer behind the JS/HTML5 client-side checks)."""
from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm

from .models import Company, Placement, User


class StudentRegisterForm(UserCreationForm):
    first_name = forms.CharField(max_length=80)
    last_name = forms.CharField(max_length=80)
    email = forms.EmailField()
    student_number = forms.CharField(max_length=20)
    advisor = forms.ModelChoiceField(queryset=User.objects.filter(role=User.Role.ADVISOR, is_active=True),
                                     empty_label="Select your advisor / mentor")
    company_name = forms.CharField(max_length=150, label="Host company")
    company_address = forms.CharField(max_length=255, required=False)
    required_hours = forms.IntegerField(min_value=1, max_value=2000, initial=486)
    start_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    end_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email", "student_number")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():                 # Bootstrap 5 styling hooks
            css = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = css
        self.fields["advisor"].label_from_instance = lambda u: u.display_name

    def clean_student_number(self):
        number = self.cleaned_data["student_number"].strip()
        if User.objects.filter(student_number=number).exists():
            raise forms.ValidationError("This student number is already registered.")
        return number

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if start and end and end <= start:
            self.add_error("end_date", "End date must be after the start date.")
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.STUDENT
        user.student_number = self.cleaned_data["student_number"]
        if commit:
            user.save()
            company, _ = Company.objects.get_or_create(
                name=self.cleaned_data["company_name"].strip(),
                defaults={"address": self.cleaned_data.get("company_address", "")},
            )
            Placement.objects.create(
                student=user, advisor=self.cleaned_data["advisor"], company=company,
                required_hours=self.cleaned_data["required_hours"],
                start_date=self.cleaned_data["start_date"], end_date=self.cleaned_data["end_date"],
            )
        return user


def validate_pdf_upload(upload):
    """Secure upload validation: extension, declared MIME type, size, and real file signature."""
    errors = []
    if upload is None:
        return ["Please choose a PDF file."]
    if not upload.name.lower().endswith(".pdf"):
        errors.append("Only .pdf files are allowed.")
    if upload.content_type != "application/pdf":
        errors.append("File type must be application/pdf.")
    if upload.size > settings.MAX_UPLOAD_BYTES:
        errors.append(f"File is too large (max {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")
    if upload.size == 0:
        errors.append("File is empty.")
    head = upload.read(5)
    upload.seek(0)
    if head != b"%PDF-":                      # magic bytes: the file must really be a PDF
        errors.append("File content is not a valid PDF.")
    return errors
