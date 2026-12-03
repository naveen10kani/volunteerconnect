from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from .models import Announcement, Event, Shift, Zone

User = get_user_model()


class RegisterForm(UserCreationForm):
    display_name = forms.CharField(max_length=60, label="Your name")

    class Meta:
        model = User
        fields = ("username", "display_name")


class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ("title", "venue", "description")
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}


class ShiftForm(forms.ModelForm):
    start = forms.DateTimeField(widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                                input_formats=["%Y-%m-%dT%H:%M"])
    end = forms.DateTimeField(widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
                              input_formats=["%Y-%m-%dT%H:%M"])

    class Meta:
        model = Shift
        fields = ("event", "zone", "title", "start", "end", "capacity", "required_skill")

    def __init__(self, *a, user=None, **kw):
        super().__init__(*a, **kw)
        if user is not None and user.profile.role == "zone_lead":
            self.fields["zone"].queryset = Zone.objects.filter(lead=user)

    def clean(self):
        d = super().clean()
        if d.get("start") and d.get("end") and d["end"] <= d["start"]:
            raise forms.ValidationError("End time must be after the start time.")
        if d.get("capacity") is not None and d["capacity"] < 1:
            raise forms.ValidationError("Capacity must be at least 1.")
        return d


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ("kind", "message")
